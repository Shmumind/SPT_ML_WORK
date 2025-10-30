from __future__ import annotations
import json, os
from typing import Dict, List, Optional
import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.utils.data import Dataset, DataLoader
from transformers import AutoModel, AutoTokenizer

BACKBONE = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

class _CSV(Dataset):
    def __init__(self, df: pd.DataFrame, label2id: Dict[str, int], tokenizer, max_length: int = 128) -> None:
        self.df = df.reset_index(drop=True)
        self.label2id = label2id
        self.tok = tokenizer
        self.max_length = max_length
    def __len__(self): return len(self.df)
    def __getitem__(self, i: int):
        r = self.df.iloc[i]
        text = str(r["header_text"])
        if str(r.get("sample_text") or ""):
            text = f"{text} [SEP] {r['sample_text']}"
        enc = self.tok(text, truncation=True, max_length=self.max_length, return_tensors="pt")
        item = {k: v.squeeze(0) for k, v in enc.items()}
        item["label"] = torch.tensor(self.label2id[str(r["label"])], dtype=torch.long)
        return item

class ColumnTrainer:
    def __init__(self, model_dir: str = "models/column_classifier") -> None:
        self.model_dir = model_dir
        os.makedirs(self.model_dir, exist_ok=True)
        self.tokenizer = AutoTokenizer.from_pretrained(BACKBONE)

    def train(self, dataset_path: str, epochs: int = 3, lr: float = 2e-5, batch_size: int = 32) -> None:
        if not os.path.exists(dataset_path):
            raise FileNotFoundError(dataset_path)
        df = pd.read_csv(dataset_path)
        if df.empty:
            raise ValueError("Dataset is empty. Add rows via /ml/active_label or prepare labeled excels.")
        labels = sorted(df["label"].astype(str).unique().tolist())
        label2id = {l: i for i, l in enumerate(labels)}

        # split
        df = df.sample(frac=1.0, random_state=42).reset_index(drop=True)
        n_val = max(1, int(len(df) * 0.15))
        tr, va = df.iloc[:-n_val], df.iloc[-n_val:]

        train_ds = _CSV(tr, label2id, self.tokenizer)
        val_ds = _CSV(va, label2id, self.tokenizer)

        backbone = AutoModel.from_pretrained(BACKBONE)
        hidden = backbone.config.hidden_size
        head = nn.Linear(hidden, len(labels))

        device = "cuda" if torch.cuda.is_available() else "cpu"
        backbone.to(device).eval()  # freeze backbone
        for p in backbone.parameters():
            p.requires_grad = False
        head.to(device).train()

        opt = torch.optim.AdamW(head.parameters(), lr=lr)
        loss_fn = nn.CrossEntropyLoss()

        def mean_pool(out_last_hidden, attn_mask):
            mask = attn_mask.unsqueeze(-1).type_as(out_last_hidden)
            return (out_last_hidden * mask).sum(1) / torch.clamp(mask.sum(1), min=1e-6)

        def run_epoch(ds, train=True):
            dl = DataLoader(ds, batch_size=batch_size, shuffle=train)
            total, correct, total_loss = 0, 0, 0.0
            for batch in dl:
                input_ids = batch["input_ids"].to(device)
                attention_mask = batch["attention_mask"].to(device)
                labels = batch["label"].to(device)
                with torch.no_grad():
                    out = backbone(input_ids=input_ids, attention_mask=attention_mask)
                    pooled = mean_pool(out.last_hidden_state, attention_mask)
                logits = head(pooled)
                loss = loss_fn(logits, labels)
                if train:
                    opt.zero_grad()
                    loss.backward()
                    opt.step()
                total_loss += float(loss.item()) * input_ids.size(0)
                preds = logits.argmax(dim=-1)
                correct += int((preds == labels).sum().item())
                total += int(input_ids.size(0))
            return total_loss / max(1, total), correct / max(1, total)

        for ep in range(epochs):
            tr_loss, tr_acc = run_epoch(train_ds, True)
            va_loss, va_acc = run_epoch(val_ds, False)
            print(f"Epoch {ep+1}/{epochs} - train loss {tr_loss:.4f} acc {tr_acc:.3f} | val loss {va_loss:.4f} acc {va_acc:.3f}")

        # save head and config
        torch.save(head.state_dict(), os.path.join(self.model_dir, "classifier.pt"))
        cfg = {
            "backbone_name": BACKBONE,
            "embedding_dim": int(hidden),
            "class_names": labels,
            "num_labels": int(len(labels)),
        }
        with open(os.path.join(self.model_dir, "config.json"), "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        self.tokenizer.save_pretrained(self.model_dir)
