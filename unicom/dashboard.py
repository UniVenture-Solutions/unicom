"""Read-only, current-user receivable aggregates using Frappe's query permissions."""
from decimal import Decimal
import frappe
from frappe.model import get_permitted_fields
from frappe.utils import add_days, today
from unicom.monthly_dashboard import _list, _readable, percent_change

INVOICE_FIELDS = {'name', 'docstatus', 'is_return', 'posting_date', 'outstanding_amount', 'party_account_currency'}


def receivables_summary(user, include_comparison=False):
    unavailable = {'available': False}
    if 'erpnext' not in frappe.get_installed_apps() or not frappe.db.exists('DocType', 'Sales Invoice'):
        return unavailable
    if not frappe.has_permission('Sales Invoice', ptype='read', user=user):
        return unavailable
    if not INVOICE_FIELDS.issubset(get_permitted_fields('Sales Invoice', user=user, permission_type='read')):
        return unavailable
    amount_field = frappe.get_meta('Sales Invoice').get_field('outstanding_amount')
    if not amount_field or amount_field.fieldtype != 'Currency' or amount_field.options != 'party_account_currency':
        return unavailable
    day = today()
    cutoff = add_days(day, -30)
    filters = {'docstatus': 1, 'is_return': 0, 'outstanding_amount': ['>', 0], 'posting_date': ['<=', day]}
    try:
        overdue = frappe.get_list('Sales Invoice', fields=[{'COUNT': 'name', 'as': 'invoice_count'}],
                                 filters={**filters, 'posting_date': ['<=', cutoff]},
                                 order_by='', limit_page_length=0, ignore_permissions=False, user=user)
        groups = frappe.get_list('Sales Invoice', fields=['party_account_currency', {'SUM': 'outstanding_amount', 'as': 'amount'}, {'COUNT': 'name', 'as': 'invoice_count'}],
                                filters=filters, group_by='party_account_currency', order_by='party_account_currency',
                                limit_page_length=0, ignore_permissions=False, user=user)
    except frappe.PermissionError:
        return unavailable
    totals, omitted = [], 0
    for group in groups:
        currency = group.get('party_account_currency')
        if not isinstance(currency, str) or not currency.strip() or currency != currency.strip():
            omitted += int(group['invoice_count'])
            continue
        amount = format(Decimal(str(group['amount'])), 'f')
        if '.' in amount:
            amount = amount.rstrip('0').rstrip('.')
        totals.append({'currency': currency, 'amount': amount})
    overdue_count = int(overdue[0]['invoice_count']) if overdue else 0
    result = {'available': True, 'date': day, 'cutoff_date': str(cutoff),
              'overdue_count': overdue_count, 'receivables': totals, 'omitted_currency_count': omitted}
    if not include_comparison:
        return result
    result.update(overdue_change_pct=None, comparison_date=None)
    snapshot = _previous_receivables(user, day)
    if snapshot is None:
        return result
    previous_day, previous_count, previous_totals = snapshot
    for total in totals:
        total['change_pct'] = percent_change(total['amount'], previous_totals.get(total['currency'], 0))
    current_currencies = {total['currency'] for total in totals}
    totals.extend({'currency': currency, 'amount': '0', 'change_pct': '-100'}
                  for currency in sorted(previous_totals.keys() - current_currencies))
    result.update(overdue_change_pct=percent_change(overdue_count, previous_count), comparison_date=str(previous_day))
    return result


_INVOICE_LEDGER_FIELDS = {'company', 'debit_to', 'customer'}
_PLE_FIELDS = {'company', 'account', 'party', 'party_type', 'account_type',
               'against_voucher_no', 'against_voucher_type', 'account_currency',
               'amount_in_account_currency', 'delinked', 'posting_date'}


def _ledger_balances(user, invoice_names, when):
    keys = ['against_voucher_no', 'company', 'account', 'party', 'account_currency']
    rows = _list(
        'Payment Ledger Entry', user, fields=keys + [{'SUM': 'amount_in_account_currency', 'as': 'balance'}],
        filters={'against_voucher_no': ['in', invoice_names], 'against_voucher_type': 'Sales Invoice',
                 'account_type': 'Receivable', 'party_type': 'Customer', 'delinked': 0,
                 'posting_date': ['<=', when]},
        group_by=','.join(keys), order_by='',
    )
    return {
        (row.against_voucher_no, row.company, row.account, row.party, row.account_currency):
        max(Decimal(0), Decimal(str(row.balance or 0)))
        for row in rows
    }


def _previous_receivables(user, day):
    if not (_readable('Sales Invoice', INVOICE_FIELDS | _INVOICE_LEDGER_FIELDS, user)
            and _readable('Payment Ledger Entry', _PLE_FIELDS, user)):
        return None

    previous_day = add_days(day[:7] + '-01', -1)
    previous_cutoff = add_days(previous_day, -30)
    invoice_fields = ['name', 'company', 'debit_to', 'customer', 'party_account_currency',
                      'outstanding_amount', 'posting_date']
    totals = {}
    overdue_count = 0
    try:
        invoices = _list(
            'Sales Invoice', user, fields=invoice_fields,
            filters={'docstatus': 1, 'is_return': 0, 'posting_date': ['<=', previous_day]}, order_by='name',
        )
        for start in range(0, len(invoices), 1000):
            batch = invoices[start:start + 1000]
            names = [invoice.name for invoice in batch]
            current = _ledger_balances(user, names, day)
            previous = _ledger_balances(user, names, previous_day)
            for invoice in batch:
                key = (invoice.name, invoice.company, invoice.debit_to, invoice.customer, invoice.party_account_currency)
                outstanding = max(Decimal(0), Decimal(str(invoice.outstanding_amount or 0)))
                # A ledger the viewer only partly sees can disagree with the live invoice.
                # In that case the comparison is unavailable.
                if key not in current or abs(current[key] - outstanding) > Decimal('0.005'):
                    return None
                amount = previous.get(key, Decimal(0))
                if amount > 0:
                    currency = invoice.party_account_currency
                    if not currency or currency != currency.strip():
                        return None
                    totals[currency] = totals.get(currency, Decimal(0)) + amount
                    overdue_count += int(str(invoice.posting_date) <= str(previous_cutoff))
    except frappe.PermissionError:
        return None
    return previous_day, overdue_count, totals
