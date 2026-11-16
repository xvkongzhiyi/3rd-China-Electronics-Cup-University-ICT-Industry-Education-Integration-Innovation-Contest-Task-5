from dataclasses import asdict, dataclass, field

PARSER_VERSION = "2.1.0"


@dataclass
class Fragment:
    text: str
    page_no: int | None = None
    dom_path: str | None = None
    table_no: int | None = None
    row_no: int | None = None
    bbox_json: str | None = None


@dataclass
class ParseResult:
    fragments: list[Fragment] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)
