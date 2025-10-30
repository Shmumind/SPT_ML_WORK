import axios from "axios";

export interface DetectItem {
  column: string;
  cell: string;
  confidence: number;
  preview: string[][];
}

export interface HeaderOption {
  column: string;      // буква
  headerText: string;
  sampleText: string;
}

export interface DetectResponse {
  result: Record<string, DetectItem>;
  segments?: {
    above: { rowStart: number; rowEnd: number };
    table: { headerRow: number; dataRowStart: number; dataRowEnd: number; colLeft: string; colRight: string };
    below: { rowStart: number; rowEnd: number };
  };
  vat?: { hasVAT: boolean; rate: number; sourceCell?: string; confidence: number };
  contract?: {
    number?: { value?: string; cell?: string; confidence: number };
    date?: { value?: string; cell?: string; confidence: number };
  };
  parties?: {
    customer?: { name?: string; cell?: string; confidence: number };
    contractor?: { name?: string; cell?: string; confidence: number };
  };
  merge_info?: { tables_found: number; groups: number; notes: string[] };
  headers?: HeaderOption[];
  all_labels?: string[];
}

const API = axios.create({
  baseURL: "http://127.0.0.1:8000",
});

export async function uploadExcel(file: File) {
  const form = new FormData();
  form.append("file", file);
  const { data } = await API.post("/upload", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data as { uploadId: number; path: string };
}

export async function detectColumns(uploadId: number) {
  const { data } = await API.get<DetectResponse>(`/ml/detect_columns/${uploadId}`);
  return data;
}

export async function sendActiveLabel(payload: {
  uploadId: number;
  columnLetter: string;
  label: string;
  headerText: string;
  sampleText: string;
}) {
  const { data } = await API.post("/ml/active_label", payload);
  return data;
}
