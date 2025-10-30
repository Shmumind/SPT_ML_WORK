import React, { useMemo, useState } from "react";
import { uploadExcel, detectColumns, sendActiveLabel, DetectResponse, HeaderOption } from "../api";
import FileDrop from "../components/FileDrop";

const FALLBACK_LABELS = ["Наименование", "Ед.изм.", "Кол-во", "Цена СМР", "Цена материалов", "НДС"];

export default function DetectPage() {
  const [file, setFile] = useState<File | null>(null);
  const [uploadId, setUploadId] = useState<number | null>(null);
  const [resp, setResp] = useState<DetectResponse | null>(null);
  const [err, setErr] = useState<string>("");

  async function onSend() {
    if (!file) return;
    setErr("");
    try {
      const u = await uploadExcel(file);
      setUploadId(u.uploadId);
      const d = await detectColumns(u.uploadId);
      setResp(d);
      console.log("Detect response:", d);
    } catch (e: any) {
      setErr(e?.message || "Ошибка запроса");
      alert("Ошибка: " + (e?.message || "Неизвестная"));
    }
  }

  const labelsToShow = useMemo(() => {
    const arr = resp?.all_labels?.filter(l => l !== "Прочее") ?? FALLBACK_LABELS;
    return arr;
  }, [resp]);

  return (
    <div style={{ maxWidth: 980, margin: "20px auto", fontFamily: "Inter, system-ui, Arial" }}>
      <h1>Распознавание столбцов Excel</h1>
      <FileDrop onFile={setFile} />
      <button onClick={onSend} disabled={!file} style={{ marginTop: 12, padding: "8px 16px" }}>
        Загрузить и распознать
      </button>
      {err && <div style={{ color: "crimson", marginTop: 8 }}>{err}</div>}

      {uploadId && resp && (
        <div style={{ marginTop: 24 }}>
          <h3>Результаты</h3>
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr>
                <th style={th}>Поле</th>
                <th style={th}>Колонка</th>
                <th style={th}>Ячейка</th>
                <th style={th}>Уверенность</th>
                <th style={th}>Подтвердить</th>
              </tr>
            </thead>
            <tbody>
              {labelsToShow.map((label) => {
                const it = resp.result[label];
                return (
                  <Row
                    key={label}
                    label={label}
                    it={it}
                    headers={resp.headers ?? []}
                    uploadId={uploadId!}
                  />
                );
              })}
            </tbody>
          </table>

          {/* Договор */}
          <Block title="📄 Договор">
            <KV k="Номер" v={resp?.contract?.number?.value} sub={resp?.contract?.number?.cell} />
            <KV k="Дата" v={resp?.contract?.date?.value} sub={resp?.contract?.date?.cell} />
          </Block>

          {/* НДС */}
          <Block title="💰 НДС">
            <div>
              {resp?.vat
                ? resp.vat.hasVAT
                  ? `С НДС ${resp.vat.rate}% (уверенность ${(resp.vat.confidence * 100).toFixed(1)}%)`
                  : `Без НДС (уверенность ${(resp.vat.confidence * 100).toFixed(1)}%)`
                : "—"}
            </div>
          </Block>

          {/* Стороны */}
          <Block title="🏢 Стороны">
            <KV k="Заказчик" v={resp?.parties?.customer?.name} sub={resp?.parties?.customer?.cell} />
            <KV k="Подрядчик" v={resp?.parties?.contractor?.name} sub={resp?.parties?.contractor?.cell} />
          </Block>

          {/* Сегменты */}
          {resp?.segments && (
            <Block title="📐 Сегменты листа">
              <pre style={{ background: "#fafafa", padding: 8 }}>{JSON.stringify(resp.segments, null, 2)}</pre>
            </Block>
          )}

          {/* Merge */}
          {resp?.merge_info && (
            <div style={{ marginTop: 10, color: "#555" }}>
              Объединено таблиц: {resp.merge_info.tables_found} (групп: {resp.merge_info.groups})
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function Row({
  label,
  it,
  headers,
  uploadId,
}: {
  label: string;
  it?: { column: string; cell: string; confidence: number; preview: string[][] };
  headers: HeaderOption[];
  uploadId: number;
}) {
  const [selected, setSelected] = React.useState<string>("");
  const selectedHeader = headers.find(h => h.column === selected);

  async function submit() {
    if (it) {
      // обычное подтверждение
      await sendActiveLabel({
        uploadId,
        columnLetter: it.column,
        label,
        headerText: label,
        sampleText: "",
      });
      alert("Подтверждено");
    } else {
      // назначение из выпадающего списка
      if (!selectedHeader) {
        alert("Выберите колонку из списка");
        return;
      }
      await sendActiveLabel({
        uploadId,
        columnLetter: selectedHeader.column,
        label,
        headerText: selectedHeader.headerText || label,
        sampleText: selectedHeader.sampleText || "",
      });
      alert("Сохранено в датасет");
    }
  }

  return (
    <tr>
      <td style={td}>{label}</td>
      <td style={td}>
        {it ? it.column : (
          <select value={selected} onChange={e => setSelected(e.target.value)}>
            <option value="">— выбрать колонку —</option>
            {headers.map((h) => (
              <option key={h.column + h.headerText} value={h.column}>
                {h.column}: {h.headerText || "(пусто)"}
              </option>
            ))}
          </select>
        )}
      </td>
      <td style={td}>{it ? it.cell : "—"}</td>
      <td style={td}>{it ? (it.confidence * 100).toFixed(1) + "%" : "—"}</td>
      <td style={td}>
        <button onClick={submit}>OK</button>
        {!it && selectedHeader && (
          <div style={{ fontSize: 12, color: "#666", marginTop: 4 }}>
            Пример: {selectedHeader.sampleText || "—"}
          </div>
        )}
      </td>
    </tr>
  );
}

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div style={{ marginTop: 16 }}>
      <h3>{title}</h3>
      <div>{children}</div>
    </div>
  );
}

function KV({ k, v, sub }: { k: string; v?: string | null; sub?: string | null }) {
  return (
    <div style={{ marginBottom: 6 }}>
      <b>{k}:</b> {v || "—"} {sub ? <span style={{ color: "#888" }}>({sub})</span> : null}
    </div>
  );
}

const th: React.CSSProperties = { borderBottom: "1px solid #ddd", textAlign: "left", padding: 8 };
const td: React.CSSProperties = { borderBottom: "1px solid #eee", padding: 8 };
