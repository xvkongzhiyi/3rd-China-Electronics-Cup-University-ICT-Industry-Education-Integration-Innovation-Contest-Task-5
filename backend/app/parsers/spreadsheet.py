import io

from openpyxl import load_workbook

from .base import Fragment, ParseResult


def parse_spreadsheet(data: bytes, kind="xlsx") -> ParseResult:
    result = ParseResult()
    if kind == "xls":
        import xlrd
        book = xlrd.open_workbook(file_contents=data, on_demand=True)
        for ti, sheet in enumerate(book.sheets()):
            for ri in range(min(sheet.nrows, 50000)):
                values = [str(v) if v != "" else "" for v in sheet.row_values(ri)]
                if any(values): result.fragments.append(Fragment(" | ".join(values), table_no=ti, row_no=ri, dom_path=sheet.name))
        book.release_resources()
    else:
        book = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        for ti, sheet in enumerate(book):
            for ri, row in enumerate(sheet.iter_rows(max_row=min(sheet.max_row or 50000, 50000))):
                values = [str(c.value) if c.value is not None else "" for c in row]
                if any(values): result.fragments.append(Fragment(" | ".join(values), table_no=ti, row_no=ri + 1, dom_path=sheet.title))
        book.close()
    return result
