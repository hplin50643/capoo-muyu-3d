# 咖波木魚 3D 列印模型

依專案參考照片製作的木魚、愛心敲棒與可拆底蓋，包含 STL、彩色 3MF、建模程式與驗證報告。目前交付版本為 **v6**。

[下載 v6 完整列印包](output/Capoo_Muyu_Print_Package_v6.zip) · [列印與組裝說明](output/README_列印說明.txt) · [耳部調整對照](output/ear_comparison_v6.png)

![v6 模型預覽](output/preview_v6.png)

- 木魚約 100 × 92 × 95 mm；敲棒長約 150 mm。
- v6 依新增照片調整耳根與肩部圓弧，減少近乎筆直的側邊，讓耳朵更自然地連接圓潤身體。
- 血斑與血滴沿用 v5 上移 3 mm 的位置；其餘外型與五官保持左右對稱，誤差見本版網格驗證報告。
- 木魚兩端聲孔為直徑 16 mm 的圓柱孔，孔心對齊橫槽中線；斜視時呈橢圓。
- `output/STL/`：三個完整單色列印模型。
- `output/*_Prusa.3mf`：PrusaSlicer 多零件彩色專案。
- `output/*_Bambu_Orca.3mf`：Bambu／Orca 格式，已用 OrcaSlicer 實際讀回驗證。
- `output/*_Color.3mf`：標準彩色交換格式；`output/color_parts/` 保留分色 STL。
- `scripts/`：建模、渲染、相容性檢查與試切程式；根目錄商品照片保留作為外觀參考。

所有主模型與分色 STL 均已檢查封閉性；12 個 3MF 嚴格讀回通過。木魚、敲棒與底蓋已用通用設定完成試切，尚未實體列印。切片前請選擇自己的機型與耗材，依列印說明配置支撐；此儲存庫不含可直接送至印表機的 G-code。

驗證紀錄見 `output/validation.json`、`output/independent_qa.json`、`output/bilateral_symmetry_v6.json`、`output/slice_check.json` 與格式相容性報告。`output/SHA256SUMS.txt` 可核對交付檔案；保留名稱含 v4 的開口檢查，記錄沿用的圓孔設計與本版網格量測。既有照片對照沿用 v4 估計相機，新增照片對照使用本版估計視角，詳見圖片標註。

使用 Python 3.13 重新產生模型：

```powershell
python -m pip install --target .tools/pythonlibs -r requirements.txt
python scripts/build_capoo.py
python scripts/verify_print.py
python scripts/verify_symmetry_v5.py --report output/bilateral_symmetry_v6.json --enforce
python scripts/verify_opening_v4.py --mesh
python scripts/render_preview.py
```

Cycles 高清渲染另需 `bpy`；原生 Orca 匯出與試切另需對應的切片器執行檔，詳見列印說明。下載的工具、建置暫存、試切 G-code 與日誌不納入版本控制。
