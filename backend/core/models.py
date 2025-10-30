from __future__ import annotations
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class UploadResult(BaseModel):
    uploadId: int
    path: str


class DetectItem(BaseModel):
    column: str
    cell: str
    confidence: float
    preview: List[List[str]] = Field(default_factory=list)


class ActiveLabelIn(BaseModel):
    uploadId: int
    columnLetter: str
    label: str
    headerText: str
    sampleText: str


# ---- Новые схемы ----

class SegmentInfo(BaseModel):
    rowStart: int
    rowEnd: int


class TableSegment(BaseModel):
    headerRow: int
    dataRowStart: int
    dataRowEnd: int
    colLeft: str
    colRight: str


class SegmentsOut(BaseModel):
    above: SegmentInfo
    table: TableSegment
    below: SegmentInfo


class VATInfo(BaseModel):
    hasVAT: bool
    rate: int
    sourceCell: Optional[str] = None
    confidence: float


class PartyInfo(BaseModel):
    name: Optional[str] = None
    cell: Optional[str] = None
    details: Dict[str, str] = Field(default_factory=dict)
    confidence: float = 0.0


class ContractField(BaseModel):
    value: Optional[str] = None
    cell: Optional[str] = None
    confidence: float = 0.0


class ContractInfo(BaseModel):
    number: Optional[ContractField] = None
    date: Optional[ContractField] = None


class MergeInfo(BaseModel):
    tables_found: int
    groups: int
    notes: List[str] = Field(default_factory=list)


class HeaderOption(BaseModel):
    column: str           # буква колонки
    headerText: str       # текст заголовка
    sampleText: str       # пару примеров под заголовком (склеенные)


class DetectResult(BaseModel):
    result: Dict[str, DetectItem]
    segments: Optional[SegmentsOut] = None
    vat: Optional[VATInfo] = None
    contract: Optional[ContractInfo] = None
    parties: Optional[Dict[str, PartyInfo]] = None
    merge_info: Optional[MergeInfo] = None
    headers: Optional[List[HeaderOption]] = None
    all_labels: Optional[List[str]] = None
