"""Numbers in a goal that name one thing, such as "order 7139", and not a year, an amount or a quantity.

Goal search leaves plain numbers out, because years and amounts match anything. An order number is the opposite: it
is the one word that finds the right work, and without it a question about one order is answered with the newest ones.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

# What a number can belong to, in the languages goals are often written in. Not a list of everything: other numbers
# of four digits or more count when nothing after them makes them a quantity.
_ONE = (
    "order|purchase order|sales order|work order|po|invoice|credit note|quote|quotation|offer|ticket|case|claim|issue|request|"
    "incident|bug|job|booking|reservation|shipment|delivery|return|project|contract|agreement|customer|client|supplier|vendor|"
    "account|article|item|product|policy|receipt|payment|voucher|report|task|pr|pull request|"
    "ärende|ärendet|ordern|inköpsorder|faktura|fakturan|kreditnota|kreditfaktura|offert|offerten|kund|kundnummer|ordernummer|"
    "fakturanummer|avtal|bokning|projekt|"
    "bestellung|auftrag|rechnung|angebot|vorgang|kunde|kundennummer|bestellnummer|rechnungsnummer|auftragsnummer|"
    "commande|facture|devis|dossier|pedido|factura|presupuesto")
_MANY = (
    "orders|purchase orders|sales orders|work orders|invoices|credit notes|quotes|quotations|offers|tickets|cases|claims|issues|"
    "requests|incidents|bugs|jobs|bookings|shipments|deliveries|returns|contracts|customers|items|reports|tasks|prs|"
    "ordrar|fakturor|offerter|ärenden|kunder|bestellungen|aufträge|rechnungen|angebote")
_NUMBER_WORD = r"(?:no\.?|nr\.?|num\.?|number|nummer|id|ref\.?|reference|#|№)"
_NUMBER = r"(?<![\d.,/:-])\d{3,}(?![\d%‰]|[.,/:-]\d)"
_AND = r"\s*(?:,|&|/|\band\b|\bor\b|\boch\b|\beller\b|\bund\b|\boder\b|,\s*and\b)\s*#?\s*"
_MARKED = re.compile(
    rf"(?:\b(?P<one>{_ONE})\s*(?P<word>{_NUMBER_WORD})?\s*[:(]?\s*|\b(?P<many>{_MANY})\s*{_NUMBER_WORD}?\s*[:(]?\s*|(?P<hash>#|№)\s*)"
    rf"(?P<numbers>{_NUMBER}(?:{_AND}{_NUMBER})*)", re.I)
_QUANTITY = re.compile(
    r"\s*(?:[€$£¥]|(?:kr|sek|nok|dkk|usd|eur|euros?|gbp|dollars?|pounds?|kronor|pcs|pieces|st|stycken|stück|units?|copies|"
    r"kg|g|km|m|mm|cm|kb|mb|gb|hours?|h|minutes?|min|days?|weeks?|months?|years?|pages?|people|times|rows|lines)\b)", re.I)
# "Order 300 valves" asks for something to be done; "order 7139" names an order.
_ASKED_FOR = re.compile(r"(?:^|[.!?:]\s*|\b(?:to|please|and|then|you|must|should|will)\s+)$", re.I)
_LOOSE = re.compile(r"(?<![\w.,/:€$£¥#-])\d{4,}(?=\s*(?:[?!;)]|[.,](?!\d)|$)|\s+(?:is|was|has|did|and|to|from|in|on|for|again|now)\b)")
MAX_NUMBERS = 3


def _year(number: str) -> bool:
    return len(number) == 4 and number[:2] in {"19", "20"}


def goal_numbers(goal: str) -> tuple[list[str], list[str]]:
    """The numbers that name one thing, and of these the ones the goal itself says what they are ("order 7139")."""
    said: list[str] = []
    for found in _MARKED.finditer(goal):
        if _QUANTITY.match(goal, found.end()):
            continue
        plain = bool(found["one"]) and not found["word"]
        more = re.match(r"\s+[^\W\d_]", goal[found.end():])
        for number in re.findall(r"\d+", found["numbers"]):
            if found["many"] and _year(number):
                continue  # "the invoices 2025" are the invoices of a year
            if plain and len(number) == 3 and more and _ASKED_FOR.search(goal[:found.start()]):
                continue
            said.append(number)
    loose = [found[0] for found in _LOOSE.finditer(goal) if not _year(found[0])]
    said = list(dict.fromkeys(said))[:MAX_NUMBERS]
    return list(dict.fromkeys(said + loose))[:MAX_NUMBERS], said


def numbers_in(numbers: Iterable[str], value: Any) -> set[str]:
    """Which of these numbers the text names: "Order 7139", "SO7139" and "invoice_7139.pdf", but not 17139 or 7139.50."""
    text = str(value or "")
    return {number for number in numbers if re.search(
        rf"(?<!\d[.,])(?<![^\W_])(?:[^\W\d_]{{1,4}})?{number}(?![^\W_])(?![.,]\d)", text)}


__all__ = ["goal_numbers", "numbers_in"]
