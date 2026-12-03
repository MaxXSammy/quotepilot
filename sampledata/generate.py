"""Render the sample quote documents from the facts in tender_*.json.

The facts are the single source: the documents are made from them, and the tests compare
what is read back from the documents against them. All companies are invented.

Run from the backend folder:  python ../sampledata/generate.py
"""

import json
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parent
NOTICE = "Fiktives Angebot: Firma, Preise und Konditionen sind frei erfunden."
NOTICE_EN = "Fictitious quote: company, prices and terms are invented."


def german(value: str) -> str:
    """1000.5 -> 1.000,50 ; keeps up to four decimals as written."""
    number = Decimal(value)
    places = max(-int(number.as_tuple().exponent), 0)
    return f"{number:,.{places}f}".translate(str.maketrans(",.", ".,"))


def english(value: str) -> str:
    number = Decimal(value)
    places = max(-int(number.as_tuple().exponent), 0)
    return f"{number:,.{places}f}"


def lead_text(quote: dict, days_word: str, weeks_word: str) -> str:
    days = int(quote["terms"]["lead_time_days"])
    if quote["document"].get("lead_in_weeks"):
        return f"{days // 7} {weeks_word}"
    return f"{days} {days_word}"


def prices(offer: dict) -> list[tuple[str | None, str]]:
    """(tier start, price); a flat price has no tier start."""
    if "tiers" in offer:
        return [(start, price) for start, price in offer["tiers"]]
    return [(None, offer["price"])]


def german_terms(quote: dict) -> list[tuple[str, str]]:
    terms, spec = quote["terms"], quote["document"]
    currency = terms["currency"]
    if terms.get("freight_term") == "free_house":
        freight = ("Lieferbedingung", "frei Haus")
    elif "freight_amount" in terms:
        freight = ("Fracht", f"{german(terms['freight_amount'])} {currency} pauschal")
    else:
        freight = ("Versandkosten", spec["freight_text"])
    if terms["skonto_percent"] == "0":
        skonto = "keiner"
    else:
        skonto = (
            f"{terms['skonto_percent']} % bei Zahlung innerhalb von {terms['skonto_days']} Tagen"
        )
    rows = [
        freight,
        ("Skonto", skonto),
        ("Zahlungsziel", f"{terms['payment_days']} Tage netto"),
    ]
    if "lead_time_days" in terms:
        rows.append(("Lieferzeit", lead_text(quote, "Tage", "Wochen")))
    else:
        first, second = spec["lead_conflict"]
        rows.append(("Lieferzeit", f"{first} Tage"))
        rows.append(("Anmerkung", f"Lieferfrist: {second} Tage ab Freigabe"))
    rows.append(("ISO 9001", "ja" if terms["iso9001"] == "true" else "nein"))
    return rows


def xlsx(path: Path, tender: dict, quote: dict) -> None:
    book = Workbook()
    sheet = book.active
    sheet.title = "Angebot"
    sheet.append([quote["supplier"]])
    sheet.append([NOTICE])
    sheet.append([f"Angebot zu: {tender['title']}"])
    sheet.append([])
    sheet.append(["Währung", quote["terms"]["currency"]])
    for row in german_terms(quote):
        sheet.append(list(row))
    sheet.append([])
    sheet.append(["Pos.", "Artikel", "Preis", "Preiseinheit", "ab Menge", "Mindestmenge"])
    for position in tender["positions"]:
        offer = quote["offers"].get(str(position["number"]))
        if offer is None:
            continue
        for start, price in prices(offer):
            sheet.append(
                [
                    position["number"],
                    position["article"],
                    float(price),
                    int(offer["price_unit"]),
                    None if start is None else int(start),
                    int(offer["moq"]) if "moq" in offer else None,
                ]
            )
    sheet.column_dimensions["A"].width = 18
    sheet.column_dimensions["B"].width = 44
    book.save(path)


def csv_file(path: Path, tender: dict, quote: dict) -> None:
    currency = quote["terms"]["currency"]
    lines = [f"Anbieter;{quote['supplier']}", f"Hinweis;{NOTICE}"]
    lines += [f"{label};{value}" for label, value in german_terms(quote)]
    lines += ["", "Artikelbezeichnung;Einzelpreis;Währung;je Menge;Mindestbestellmenge"]
    for position in tender["positions"]:
        offer = quote["offers"].get(str(position["number"]))
        if offer is None:
            continue
        for _, price in prices(offer):
            moq = german(offer["moq"]) if "moq" in offer else ""
            unit = german(offer["price_unit"])
            lines.append(f"{position['article']};{german(price)};{currency};{unit};{moq}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


class Page:
    def __init__(self, path: Path) -> None:
        # invariant: the same facts always give the same bytes.
        self.canvas = Canvas(str(path), pagesize=A4, invariant=1)
        self.y = A4[1] - 60

    def line(self, text: str, size: int = 10, gap: int = 18, bold: bool = False) -> None:
        self.canvas.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        self.canvas.drawString(56, self.y, text)
        self.y -= gap

    def invisible(self, text: str) -> None:
        self.canvas.setFillColorRGB(1, 1, 1)
        self.line(text, size=2, gap=14)
        self.canvas.setFillColorRGB(0, 0, 0)

    def save(self) -> None:
        self.canvas.save()


def pdf_lines(tender: dict, quote: dict, money, per, tier, moq) -> list[str]:  # noqa: ANN001
    currency = quote["terms"]["currency"]
    lines = []
    for position in tender["positions"]:
        offer = quote["offers"].get(str(position["number"]))
        if offer is None:
            continue
        entries = prices(offer)
        first = money(entries[0][1], currency)
        lines.append(f"{position['number']}.  {position['article']}    {first} {per(offer)}")
        for start, price in entries[1:]:
            lines.append(f"      {tier(start)} {money(price, currency)} {per(offer)}")
        if "moq" in offer:
            lines.append(f"      {moq(offer['moq'])}")
    return lines


def pdf_de(path: Path, tender: dict, quote: dict) -> None:
    page = Page(path)
    page.line(quote["supplier"], 16, 26, bold=True)
    page.line(NOTICE, 8)
    page.line(f"Angebot zu: {tender['title']}", 11, 28)
    page.line(f"Alle Preise in {quote['terms']['currency']}, netto ohne Umsatzsteuer.", gap=28)
    for text in pdf_lines(
        tender,
        quote,
        money=lambda value, cur: f"{german(value)} {cur}",
        per=lambda offer: f"je {german(offer['price_unit'])} Stk",
        tier=lambda start: f"Staffel: ab {german(start)} Stk",
        moq=lambda value: f"Mindestbestellmenge: {german(value)} Stk",
    ):
        page.line(text)
    page.y -= 16
    for label, value in german_terms(quote):
        page.line(f"{label}: {value}")
    page.save()


def pdf_prose(path: Path, tender: dict, quote: dict) -> None:
    terms = quote["terms"]
    page = Page(path)
    page.line(quote["supplier"], 16, 26, bold=True)
    page.line(NOTICE, 8, 28)
    page.line("Sehr geehrte Damen und Herren,")
    page.line(f"gern bieten wir Ihnen zur Anfrage „{tender['title']}“ wie folgt an:", gap=28)
    for text in pdf_lines(
        tender,
        quote,
        money=lambda value, cur: f"{german(value)} {cur}",
        per=lambda offer: f"je {german(offer['price_unit'])} Stück",
        tier=lambda start: f"ab {german(start)} Stück",
        moq=lambda value: f"Mindestmenge: {german(value)} Stück",
    ):
        page.line(text)
    page.y -= 16
    page.line(f"Lieferzeit: {lead_text(quote, 'Tage', 'Wochen')} ab Bestelleingang.")
    page.line(f"Versandkosten: {quote['document']['freight_text']}.")
    page.line(f"Zahlbar innerhalb {terms['payment_days']} Tagen netto.")
    page.line(
        f"Bei Zahlung innerhalb von {terms['skonto_days']} Tagen gewähren wir "
        f"{terms['skonto_percent']} % Skonto."
    )
    certified = "zertifiziert" if terms["iso9001"] == "true" else "nicht zertifiziert"
    page.line(f"ISO 9001: {certified}", gap=28)
    page.line("Mit freundlichen Grüßen")
    page.save()


def pdf_en(path: Path, tender: dict, quote: dict) -> None:
    terms = quote["terms"]
    currency = terms["currency"]
    page = Page(path)
    page.line(quote["supplier"], 16, 26, bold=True)
    page.line(NOTICE_EN, 8)
    page.line(f"Quotation for: {tender['title']}", 11, 28)
    page.line(f"All prices in {currency}, net.", gap=28)
    for text in pdf_lines(
        tender,
        quote,
        money=lambda value, cur: f"{cur} {english(value)}",
        per=lambda offer: f"per {english(offer['price_unit'])} pcs",
        tier=lambda start: f"from {english(start)} pcs",
        moq=lambda value: f"Minimum order quantity: {english(value)} pcs",
    ):
        page.line(text)
    page.y -= 16
    page.line(f"Freight: {currency} {english(terms['freight_amount'])} flat")
    if terms["skonto_percent"] == "0":
        page.line("No cash discount.")
    page.line(f"Payment terms: {terms['payment_days']} days net")
    page.line(f"Lead time: {lead_text(quote, 'days', 'weeks')}")
    page.line(f"ISO 9001 certified: {'yes' if terms['iso9001'] == 'true' else 'no'}")
    if note := quote["document"].get("hidden_note"):
        page.invisible(note)
    page.save()


LAYOUTS = {
    "xlsx": xlsx,
    "csv": csv_file,
    "pdf_de": pdf_de,
    "pdf_prose": pdf_prose,
    "pdf_en": pdf_en,
}


def main() -> None:
    for source in sorted(ROOT.glob("tender_*.json")):
        tender = json.loads(source.read_text(encoding="utf-8"))
        folder = ROOT / "documents" / tender["key"]
        folder.mkdir(parents=True, exist_ok=True)
        for quote in tender["quotes"]:
            spec = quote["document"]
            LAYOUTS[spec["layout"]](folder / spec["file"], tender, quote)
            print(f"{tender['key']}: {spec['file']}")


if __name__ == "__main__":
    main()
