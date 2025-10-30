import React from "react";

type Item = { column: string; cell: string; confidence: number; preview: string[][] };
type Props = { data: Record<string, Item> };

export default function DetectTable({ data }: Props) {
  const labels = Object.keys(data);
  return (
    <table style={{ width: "100%", borderCollapse: "collapse", marginTop: 16 }}>
      <thead>
        <tr>
          <th style={th}>Поле</th>
          <th style={th}>Колонка</th>
          <th style={th}>Ячейка</th>
          <th style={th}>Уверенность</th>
        </tr>
      </thead>
      <tbody>
        {labels.map((label) => {
          const it = data[label];
          return (
            <tr key={label}>
              <td style={td}>{label}</td>
              <td style={td}>{it.column}</td>
              <td style={td}>{it.cell}</td>
              <td style={td}>{(it.confidence * 100).toFixed(1)}%</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

const th: React.CSSProperties = { borderBottom: "1px solid #ddd", textAlign: "left", padding: 8 };
const td: React.CSSProperties = { borderBottom: "1px solid #eee", padding: 8 };
