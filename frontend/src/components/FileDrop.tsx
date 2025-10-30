import React, { useState } from "react";

type Props = { onFile: (f: File) => void };

export default function FileDrop({ onFile }: Props) {
  const [drag, setDrag] = useState(false);
  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDrag(false);
        if (e.dataTransfer.files?.length) onFile(e.dataTransfer.files[0]);
      }}
      style={{ border: "2px dashed #888", padding: 24, textAlign: "center", background: drag ? "#f0f0f0" : "#fff" }}
    >
      <input type="file" accept=".xlsx" onChange={(e) => {
        if (e.target.files?.length) onFile(e.target.files[0]);
      }} />
      <div style={{ marginTop: 8, color: "#666" }}>Перетащите файл .xlsx или выберите</div>
    </div>
  );
}
