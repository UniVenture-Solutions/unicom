"""Permission-aware read-only drilldowns that retain each existing card's scope."""
from collections import defaultdict
from decimal import Decimal
from urllib.parse import quote
import frappe
from frappe.utils import today, add_days, getdate
from unicom.monthly_dashboard import _readable, _list, _amount, COMPANY_FIELDS, SALES_FIELDS, ACCOUNT_FIELDS, GL_FIELDS
from unicom.dashboard import INVOICE_FIELDS

LIMIT=50


def _link(doctype,name):
    return '/desk/'+quote(doctype.lower().replace(' ','-'),safe='')+'/'+quote(name,safe='')


def _currency(value):
    return isinstance(value,str) and bool(value.strip()) and value==value.strip()


def _sum(value):
    return Decimal(str(value or 0))


def _base(metric,day):
    return {'metric':metric,'date':day,'start_date':day[:7]+'-01','available':False,'totals':[],'count':None,
            'trend':{'available':False,'items':[]},'breakdowns':[],
            'ageing':{'available':False,'items':[]},'invoices':{'available':False,'items':[],'has_more':False,'limit':LIMIT},'omitted_currency_count':0}


def _group(items,key,label):
    return {'key':key,'label':label,'available':True,'items':items}


def _humanize(user,breakdown,doctype):
    field={'Product Representative':'full_name','Customer':'customer_name','Agent':'agent_name'}.get(doctype)
    names=sorted({item['key'] for item in breakdown['items'] if item['key']})
    if field and names and _readable(doctype,{'name',field},user):
        try:
            labels={row.name:row.get(field) for row in _list(doctype,user,fields=['name',field],filters={'name':['in',names]},order_by='')}
            for item in breakdown['items']:
                if labels.get(item['key']):item['label']=labels[item['key']]
        except frappe.PermissionError:pass
    breakdown['items'].sort(key=lambda item:(item['company'],item['currency'],-_sum(item['amount']),item['label'].casefold()))
    return breakdown


def _invoice_list(user,filters,amount,currency,company_currencies=None):
    fields={'name','posting_date',amount}
    if currency:fields.add(currency)
    else:fields.add('company')
    if not _readable('Sales Invoice',fields,user):return {'available':False,'items':[],'has_more':False,'limit':LIMIT}
    party_allowed=_readable('Sales Invoice',{'customer'},user)
    selected=['name','posting_date',amount]+([currency] if currency else ['company'])+(['customer'] if party_allowed else [])
    rows=frappe.get_list('Sales Invoice',user=user,ignore_permissions=False,fields=list(dict.fromkeys(selected)),filters=filters,order_by='posting_date desc, name desc',limit_page_length=LIMIT+1)
    result=[]
    for row in rows[:LIMIT]:
        unit=row.get(currency) if currency else company_currencies.get(row.company)
        result.append({'name':row.name,'date':str(row.posting_date),'party':row.get('customer') or '',
                       'company':row.get('company') or '', 'currency':unit if _currency(unit) else '',
                       'amount':_amount(row.get(amount)) if _currency(unit) else None,'url':_link('Sales Invoice',row.name)})
    return {'available':True,'items':result,'has_more':len(rows)>LIMIT,'limit':LIMIT}


def _sales(user,result):
    if not (_readable('Company',COMPANY_FIELDS,user) and _readable('Sales Invoice',SALES_FIELDS,user)):return
    money=frappe.get_meta('Sales Invoice').get_field('base_net_total')
    if not money or money.options!='Company:company:default_currency':return
    companies=_list('Company',user,fields=['name','default_currency'],order_by='name')
    if not companies:return
    currencies={c.name:c.default_currency for c in companies}
    filters={'company':['in',list(currencies)],'docstatus':1,'is_opening':['!=','Yes'],'posting_date':['between',[result['start_date'],result['date']]]}
    count_allowed = _readable('Sales Invoice', {'name'}, user)
    fields = ['company', {'SUM': 'base_net_total', 'as': 'amount'}]
    if count_allowed:
        fields.append({'COUNT': 'name', 'as': 'invoice_count'})
    rows = _list('Sales Invoice', user, fields=fields, filters=filters, group_by='company', order_by='company')
    if count_allowed:
        result['count'] = sum(int(row.invoice_count) for row in rows)
    totals={r.company:r.amount for r in rows};result['available']=True
    result['totals']=[{'company':c.name,'currency':c.default_currency or '', 'amount':_amount(totals.get(c.name)) if _currency(c.default_currency) else None,'available':_currency(c.default_currency)} for c in companies]
    rows=_list('Sales Invoice',user,fields=['company','posting_date',{'SUM':'base_net_total','as':'amount'}],filters=filters,group_by='company,posting_date',order_by='posting_date')
    by_company=defaultdict(list)
    for row in rows:
        if _currency(currencies[row.company]):by_company[row.company].append({'date':str(row.posting_date),'amount':_amount(row.amount)})
    result['trend']={'available':True,'items':[{'company':c.name,'currency':c.default_currency,'points':by_company[c.name]} for c in companies if _currency(c.default_currency)]}
    for field,label,doctype in [('product_representative','Product Representative','Product Representative'),('customer','Customer','Customer')]:
        meta=frappe.get_meta('Sales Invoice').get_field(field)
        breakdown={'key':field,'label':label,'available':False,'items':[]}
        if meta and meta.fieldtype=='Link' and meta.options==doctype and _readable('Sales Invoice',{field,'name'},user):
            rows=_list('Sales Invoice',user,fields=['company',field,{'SUM':'base_net_total','as':'amount'},{'COUNT':'name','as':'count'}],filters=filters,group_by='company,'+field,order_by=field)
            breakdown=_group([{'key':r.get(field) or '', 'label':r.get(field) or 'Unassigned','company':r.company,'currency':currencies[r.company], 'amount':_amount(r.amount),'count':int(r.count)} for r in rows if _currency(currencies[r.company])],field,label)
            breakdown=_humanize(user,breakdown,doctype)
        result['breakdowns'].append(breakdown)
    result['invoices']=_invoice_list(user,filters,'base_net_total',None,currencies)


def _expenses(user,result):
    if not (_readable('Company',COMPANY_FIELDS|{'default_finance_book'},user) and _readable('Account',ACCOUNT_FIELDS,user) and _readable('GL Entry',GL_FIELDS,user)):return
    companies=_list('Company',user,fields=['name','default_currency','default_finance_book'],order_by='name')
    if not companies:return
    result['available']=True;breakdown=[];series=[]
    for company in companies:
        item={'company':company.name,'currency':company.default_currency or '', 'amount':None,'available':False};result['totals'].append(item)
        if not _currency(company.default_currency):continue
        groups=_list('Account',user,fields=['name','lft','rgt'],filters={'company':company.name,'account_name':'Indirect Expenses','root_type':'Expense','is_group':1},order_by='name')
        if len(groups)!=1:continue
        group=groups[0]
        accounts=_list('Account',user,fields=['name'],filters={'company':company.name,'root_type':'Expense','is_group':0,'lft':['>',group.lft],'rgt':['<',group.rgt]},order_by='name')
        points=defaultdict(Decimal);per_account=defaultdict(Decimal)
        if accounts:
            books=['']+([company.default_finance_book] if company.default_finance_book else [])
            rows=_list('GL Entry',user,fields=['account','posting_date',{'SUM':'debit','as':'debit_sum'},{'SUM':'credit','as':'credit_sum'}],filters={'company':company.name,'account':['in',[a.name for a in accounts]],'is_cancelled':0,'is_opening':'No','voucher_type':['!=','Period Closing Voucher'],'posting_date':['between',[result['start_date'],result['date']]]},or_filters=[['finance_book','in',books],['finance_book','is','not set']],group_by='account,posting_date',order_by='posting_date')
            for row in rows:
                amount=_sum(row.debit_sum)-_sum(row.credit_sum);points[str(row.posting_date)]+=amount;per_account[row.account]+=amount
        item.update(available=True,amount=_amount(sum(points.values(),Decimal(0))))
        breakdown.extend({'key':account,'label':account,'company':company.name,'currency':company.default_currency,'amount':_amount(amount),'count':None,'url':_link('Account',account)} for account,amount in sorted(per_account.items()))
        series.append({'company':company.name,'currency':company.default_currency,'points':[{'date':day,'amount':_amount(amount)} for day,amount in sorted(points.items())]})
    result['trend']={'available':True,'items':series};result['breakdowns'].append(_group(breakdown,'account','Expense account'))


def _collection_agent_breakdown(user, filters):
    collection_field = 'custom_payment_collection_agent'
    delivery_field = 'custom_agent'
    meta = frappe.get_meta('Sales Invoice')
    agent_fields = []
    for field in (collection_field, delivery_field):
        link = meta.get_field(field)
        if link and link.fieldtype == 'Link' and link.options == 'Agent':
            agent_fields.append(field)

    label = 'Payment Collection Agent'
    if not agent_fields or not _readable('Sales Invoice', set(agent_fields), user):
        return {'key': collection_field, 'label': label, 'available': False, 'items': []}

    dimensions = [*agent_fields, 'party_account_currency']
    rows = _list(
        'Sales Invoice', user,
        fields=[*dimensions, {'SUM': 'outstanding_amount', 'as': 'amount'}, {'COUNT': 'name', 'as': 'count'}],
        filters=filters, group_by=','.join(dimensions), order_by='',
    )
    amounts = defaultdict(Decimal)
    counts = defaultdict(int)
    for row in rows:
        if not _currency(row.party_account_currency):
            continue
        agent = row.get(collection_field) or row.get(delivery_field) or ''
        group = (agent, row.party_account_currency)
        amounts[group] += _sum(row.amount)
        counts[group] += int(row.count)

    breakdown = _group([
        {'key': agent, 'label': agent or 'Unassigned', 'company': '', 'currency': currency,
         'amount': _amount(amount), 'count': counts[(agent, currency)]}
        for (agent, currency), amount in amounts.items()
    ], collection_field, label)
    return _humanize(user, breakdown, 'Agent')


def _receivables(user,result,overdue):
    if not _readable('Sales Invoice',INVOICE_FIELDS,user):return
    money=frappe.get_meta('Sales Invoice').get_field('outstanding_amount')
    if not money or money.fieldtype!='Currency' or money.options!='party_account_currency':return
    cutoff=str(add_days(result['date'],-30));result['cutoff_date']=cutoff
    filters={'docstatus':1,'is_return':0,'outstanding_amount':['>',0],'posting_date':['<=',cutoff if overdue else result['date']]}
    rows=_list('Sales Invoice',user,fields=['party_account_currency',{'SUM':'outstanding_amount','as':'amount'},{'COUNT':'name','as':'count'}],filters=filters,group_by='party_account_currency',order_by='party_account_currency')
    result['available']=True;result['count']=sum(int(row.count) for row in rows)
    for row in rows:
        if not _currency(row.party_account_currency):result['omitted_currency_count']+=int(row.count);continue
        result['totals'].append({'company':'','currency':row.party_account_currency,'amount':_amount(row.amount),'count':int(row.count),'available':True})
    if overdue:
        # Card ageing is based on posting age, not the invoice due date.
        grouped=_list('Sales Invoice',user,fields=['party_account_currency','posting_date',{'SUM':'outstanding_amount','as':'amount'},{'COUNT':'name','as':'count'}],filters=filters,group_by='party_account_currency,posting_date',order_by='posting_date')
        values={};labels={'30_60':'30–60 days','61_90':'61–90 days','91_plus':'91+ days'}
        for row in grouped:
            if not _currency(row.party_account_currency):continue
            days=(getdate(result['date'])-getdate(row.posting_date)).days;bucket='30_60' if days<=60 else '61_90' if days<=90 else '91_plus';key=(row.party_account_currency,bucket)
            values.setdefault(key,{'amount':Decimal(0),'count':0});values[key]['amount']+=_sum(row.amount);values[key]['count']+=int(row.count)
        result['ageing']={'available':True,'items':[{'key':bucket,'label':labels[bucket],'currency':currency,'amount':_amount(value['amount']),'count':value['count']} for (currency,bucket),value in sorted(values.items())]}
    for field,label,options in [('customer','Customer','Customer'),('custom_payment_collection_agent','Payment Collection Agent','Agent'),('product_representative','Product Representative','Product Representative')]:
        if field == 'custom_payment_collection_agent':
            result['breakdowns'].append(_collection_agent_breakdown(user, filters))
            continue
        breakdown={'key':field,'label':label,'available':False,'items':[]};meta=frappe.get_meta('Sales Invoice').get_field(field)
        if meta and meta.fieldtype=='Link' and meta.options==options and _readable('Sales Invoice',{field},user):
            grouped=_list('Sales Invoice',user,fields=[field,'party_account_currency',{'SUM':'outstanding_amount','as':'amount'},{'COUNT':'name','as':'count'}],filters=filters,group_by=field+',party_account_currency',order_by=field)
            breakdown=_group([{'key':r.get(field) or '', 'label':r.get(field) or 'Unassigned','company':'','currency':r.party_account_currency,'amount':_amount(r.amount),'count':int(r.count)} for r in grouped if _currency(r.party_account_currency)],field,label)
        result['breakdowns'].append(_humanize(user,breakdown,options) if breakdown['available'] else breakdown)
    result['invoices']=_invoice_list(user,filters,'outstanding_amount','party_account_currency')


def metric_detail(user,metric):
    if metric not in ('sales','expenses','credit','overdue'):frappe.throw('Invalid metric')
    result=_base(metric,today())
    if 'erpnext' not in frappe.get_installed_apps():return result
    try:
        if metric=='sales':_sales(user,result)
        elif metric=='expenses':_expenses(user,result)
        else:_receivables(user,result,metric=='overdue')
    except frappe.PermissionError:
        return _base(metric,result['date'])
    return result
