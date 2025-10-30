import pandas as pd, os
os.makedirs("storage", exist_ok=True)
df = pd.DataFrame({
    "Наименование работ": ["Монтаж опалубки", "Армирование", "Бетонирование"],
    "Ед. изм.": ["м2", "т", "м3"],
    "Кол-во": [120, 3.5, 40],
    "Цена СМР": [1500, 22000, 4000],
    "Цена материалов": [900, 45000, 2500],
    "НДС": ["20%", "20%", "20%"]
})
out = "storage/sample.xlsx"
df.to_excel(out, index=False)
print("Created:", out)
