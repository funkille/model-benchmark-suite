from decimal import Decimal
def total(items, discount, tax):
    subtotal=sum(Decimal(str(p))*q for p,q in items)
    taxed=subtotal*(1+Decimal(str(tax)))
    return round(taxed*(1-Decimal(str(discount))),2)
