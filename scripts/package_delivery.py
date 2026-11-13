"""Attach the final preview and package only deliverables, not tool installations."""
from pathlib import Path
import json, sys, hashlib, shutil
from zipfile import ZipFile, ZIP_DEFLATED
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/pythonlibs'))
sys.path.insert(0,str(ROOT/'scripts'))
from three_mf import validate_3mf
OUT=ROOT/'output'

README='''咖波木魚｜3D列印模型
版本：v6 耳根與肩部圓弧修訂／2026-11-13　單位：mm　建議保持100%比例

依專案中的三張參考照片重建外觀。背面與內部結構依列印需求設計，並非原廠工程檔。
本版依新增照片調整耳根與肩部輪廓，減少耳朵向下延伸造成的筆直側邊，讓耳朵與圓潤身體平滑銜接。
嘴角血斑與下方血滴沿用v5一同上移3.0 mm的位置，保留兩者相對位置與大小。
身體、雙耳、雙眼、黑色嘴線與開口以x=0中線鏡射建模；血跡及對應的鑲嵌凹槽是刻意保留的不對稱區域。
敲棒的愛心、手柄、笑臉與底蓋也以各自的x=0中線鏡射，保持左右對稱。
左右端孔沿用已確認的圓柱鑽孔：直徑16 mm，孔軸水平，孔心和橫槽中線同在z=20.5 mm。
兩孔沿外殼兩側朝內鑽入，各與正前方成60度；正對孔軸的截面是真圓，斜視自然呈橢圓。
整個切孔的三維形狀沿z=20.5 mm上下鏡射，左右也鏡射；兩端沒有上下偏置或獨立拉長的尖端。
眼睛沿用內傾比例，黑色嘴線保持左右鏡射；愛心與已確認的聲孔設計沿用前版。
既有照片對照沿用v4估計的相機；本次耳部對照另標明使用的正面或照片視角，並保留前後模型相同的視角與比例。
原照片未提供鏡頭資料，對齊視角仍有估計誤差；模型並非原商品的精密掃描。

一、選擇檔案
PrusaSlicer優先使用 *_Prusa.3mf：包含原生多零件與耗材顏色設定，已實際讀回確認色塊位置。
OrcaSlicer優先使用 *_Bambu_Orca.3mf：Bambu／Orca原生格式，已用Orca實際讀回；Bambu Studio介面未實際測試。
以下 *_Color.3mf 是標準交換版本：每個組件為一個主物件、各面保留材質顏色。
部分切片器不會由標準材質自動建立多色耗材槽，請優先選對應的專用3MF。
Capoo_Muyu_Color.3mf：木魚、敲棒、底蓋的彩色組件，已分開擺放在Z=0。
Capoo_Body_Color.3mf：木魚單獨彩色檔，藍／黑／桃紅三色。
Heart_Mallet_Color.3mf：愛心敲棒單獨彩色檔，桃紅／木色／米白三色。
Bottom_Cap_Color.3mf：藍色底蓋。
STL/Capoo_Body.stl：完整木魚外殼，約100 × 92 × 95 mm。
STL/Heart_Mallet.stl：一體式敲棒，約34 × 150 × 20 mm，已平放。
  愛心頭本身約34 mm寬、27.76 mm高、20 mm厚，保留鼓起曲面。
STL/Bottom_Cap.stl：底蓋，外徑55.5 mm，高6 mm。
color_parts/：保留原座標的各色STL，供不支援3MF顏色的切片器使用。
preview.png、preview_v6.png：本版實際網格的高清渲染。
body_detail_v6.png：木魚本體的實際網格近照，方便檢視耳根與肩部輪廓。
ear_comparison_v6.png：新增參考照片及耳部調整前後的實際網格對照。
blood_position_v5.png／json：保留的v4到v5血跡位置調整歷史紀錄，不代表本版耳部外形。
bilateral_symmetry_v6.json：左右鏡射檢查，區分血跡與其他外形。
ear_profile_v6.json：本版耳根與肩部輪廓的網格量測。
opening_symmetry_v4.png：圓孔截面、水平孔軸與共同中線的對稱檢查圖。
opening_mesh_check_v4.png：沿孔軸量測實際STL的圓孔輪廓。
views.png、cutaway.png：多視圖與內部剖面。
reference_comparison.png、heart_comparison.png：照片與本版實際網格的外形對照。
opening_comparison_v4.png：照片與模型使用相同視角映射、相同裁切範圍的缺口近照。
camera_alignment_v4.png、camera_fit_v4.json：沿用的v4相機對位依據與估計誤差，並非本版耳部或血滴位置量測。
camera_alignment_v6.png、camera_fit_v6.json：新增參考照片的估計視角與對位依據。
source/scripts/：建模、格式驗證、預覽與試切程式。

二、彩色3MF怎麼用
專用3MF包含真正分開的封閉色塊體積；標準Color版以合併組件及逐面base-material保存顏色，不使用貼圖。
以專案方式匯入專用3MF，保留其multipart／零件與顏色設定；選擇自己的印表機，再依名稱確認線材：
  Body_Blue、Cap_Blue         #58C4E8  藍色
  Eyes_Mouth_Black           #17222D  黑色
  Tongue_Drop_Pink、Heart_Pink #F34F70  桃紅色
  Handle_Wood                #D5A067  木色
  Smile_White                #FFF9ED  米白色
整套共有5種顏色。若設備只有4槽，可分別使用木魚與敲棒的獨立3MF；各自只需3色。
3MF顏色不等於已綁定你的AMS／MMU線材槽，請在切片前確認。
若3MF顯示成單色，請依part名稱手動分配線材；也可同時匯入該組color_parts/STL並選「作為單一多零件物件」。
不要把眼睛、嘴巴或笑臉等色塊各自落到熱床；它們須保留組裝座標並由周圍本體承托。
一般STL沒有顏色；單色印出後也可自行上色，眼睛約0.20 mm、嘴巴與血跡約0.45 mm淺浮雕。
專用3MF包含色槽與必要預設。Orca版由Orca回存，會帶有其預設設定；這些設定不是你的機器設定。
所有版本均未驗證特定印表機，沒有已切片的列印G-code。請重新選擇自己的機型、噴嘴與耗材再切片。

三、列印方向與建議起點
適用FDM設計起點：0.4 mm噴嘴、0.20 mm層高、3道外牆、5層頂底層。
材料可先用PLA。溫度、速度與冷卻使用你的機型及線材設定。
木魚：保持直立，平底朝下；約4 mm殼厚，耳根／耳部較厚。
  內部穹頂與前聲孔上沿需要支撐。切片後逐層確認內腔的支撐接觸與拆除路徑。
  別把整個聲腔填滿一般填充：它是模型內已建好的空腔。
  初次可用自動支撐；若改樹狀／organic或手動畫支撐，需重新檢查切片結果。
  依機器黏床情況加3–5 mm brim，並避免支撐落在表情外觀面。
敲棒：使用檔案原本平放方向，愛心笑臉朝上；直徑9.6 mm的手柄保持完整圓形。
  愛心底部只有一小塊接觸熱床，手柄下方約離床5.05 mm，必須啟用支撐。
  支撐需包含手柄下方與愛心底部懸垂處；本版已用45度自動snug支撐成功試切。
  可用4–5道外牆、40–60%填充增加敲棒強度，並依黏床情況加brim。
底蓋：寬圓盤朝下，環形凸緣朝上，可無支撐列印。
整組模型的XY包圍範圍約144 × 159 mm；還須預留brim、支撐與多色擦料塔空間。

四、清理與組裝
木魚前方長槽的內部核心高4.6 mm，核心上下界為z=18.2／22.8 mm。
兩端為半徑8 mm的水平圓柱孔，兩條孔軸均位於z=20.5 mm平面；孔軸與正前方各成60度。
圓孔核心上下界為z=12.5／28.5 mm，接槽處有小範圍平滑銜接；前槽連通中空腔體。
對稱性指切孔的三維幾何；從相機斜角觀看，曲面、遮擋與光線會讓上下可見範圍不同。
外唇圓滑過渡會讓外表面開口略大於上述核心尺寸，表面中央開口約6.2 mm。
外唇採名義0.8 mm圓滑過渡參數，與外殼以同一個0.30 mm網格取樣生成；實際局部半徑隨曲面變化。
底部設50 mm清理孔。先透過底孔與前槽分段取出支撐，清除鬆散碎屑，再裝底蓋。
底蓋凸緣朝內推入底孔，外部平面與底部大致齊平。
底蓋兩段均預留約0.25 mm單邊間隙，屬間隙配合；不是卡扣或保證緊配的壓入結構。
可依實際公差用少量可移除膠／薄膠帶固定；確認清理完成後再永久黏合。
敲棒是一體列印模型，無須另接手柄。輕敲即可。

五、已完成的驗證
所有主STL及分色STL重新讀回後：封閉、面向一致，未發現退化面。
標準3MF以lib3mf嚴格讀回，0 warnings；三個主STL均為單一連通實體，分色零件保留組裝座標。
顏色區域經布林分割，只有浮點舍入量級的交疊；底蓋與木魚沒有體積干涉。
主要軀幹代表殼厚約4–4.8 mm；耳根與肩部厚度隨圓潤外形變化，實際取樣見independent_qa.json。前槽和底孔均通往同一內腔。
PrusaSlicer 2.9.7已成功試切三個主STL：0.4 mm噴嘴／0.2 mm層高／3牆／15%填充。
  木魚與敲棒採45度自動snug支撐；底蓋無支撐；三檔均exit 0，無warning/error/repair提示。
  此次通用設定的木魚支撐量偏多，請依實際設備檢查並調整。
尚未實際列印，因此支撐清理手感、底蓋實際配合、耐敲程度與音色仍需打樣確認。
塑膠中空結構的敲擊音色受材料、填充、支撐清理和底蓋固定影響，不保證等同木製木魚或照片商品。
validation.json、independent_qa.json、slice_check.json提供詳細紀錄；測試G-code沒有放進交付包。
opening_symmetry_v4.json提供真圓截面、孔心同高與上下鏡射檢查。
bilateral_symmetry_v6.json提供本版實際網格的左右對稱檢查與數值誤差。
ear_profile_v6.json提供耳根與肩部曲線量測；照片視角與遮擋會影響輪廓比較。
prusa_compatibility.json及bambu_compatibility.json記錄專用3MF的實際讀回結果。

六、重新生成
進入source目錄，使用Python 3.13：
  python -m pip install --target .tools/pythonlibs -r requirements.txt
  python scripts/build_capoo.py
  python scripts/render_preview.py
  python scripts/verify_print.py
生成的檔案會在source/output；build/scene.json保存實際網格的預覽配置。
build_capoo.py會同時生成標準Color與Prusa專用版本，原components中間資料在build/component_source。
Orca專用版另用export_bambu.py產生並由Orca回存，需另備Windows版OrcaSlicer：
  python scripts/export_bambu.py build/component_source/Capoo_Muyu_Color.3mf output/Capoo_Muyu_Bambu_Orca.3mf "你的OrcaSlicer.exe路徑"
建模參數位於build_capoo.py、body_shape_v6.py與heart_shape_v2.py；radial_circle_slot_v4.py定義水平真圓孔、對稱中心槽與外緣圓滑過渡。
各色塊共享同一組裝座標。
高清Cycles預覽另外需要Python bpy套件，使用render_cycles.py；一般建模與VTK預覽不需要它。
重新產生照片對照圖時，需另將專案中的三張原始參考照片放在source目錄。
試切程式需要另外下載官方portable PrusaSlicer，參見scripts/slice_smoke.py。

格式參考
3MF Core規格（displaycolor與零件組裝）：
https://github.com/3MFConsortium/spec_core/blob/master/3MF%20Core%20Specification.md
Prusa多材質模型匯入與零件分配：
https://help.prusa3d.com/article/importing-multi-material-model_121191
https://help.prusa3d.com/article/assigning-tools-colors-extruders_124811
PrusaSlicer官方發布：
https://github.com/prusa3d/PrusaSlicer/releases/tag/version_2.9.7
'''

def add_thumbnail(path):
    relns='http://schemas.openxmlformats.org/package/2006/relationships'
    ctns='http://schemas.openxmlformats.org/package/2006/content-types'
    with ZipFile(path) as z: contents={n:z.read(n) for n in z.namelist()}
    rels=ET.fromstring(contents['_rels/.rels'])
    if not any('thumbnail' in x.attrib.get('Type','') for x in rels):
        ET.SubElement(rels,'{'+relns+'}Relationship',{'Target':'/Metadata/thumbnail.png','Id':'rel-preview','Type':'http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail'})
    ct=ET.fromstring(contents['[Content_Types].xml'])
    if not any(x.attrib.get('Extension')=='png' for x in ct):
        ET.SubElement(ct,'{'+ctns+'}Default',{'Extension':'png','ContentType':'image/png'})
    ET.register_namespace('',relns)
    contents['_rels/.rels']=ET.tostring(rels,encoding='utf-8',xml_declaration=True)
    ET.register_namespace('',ctns)
    contents['[Content_Types].xml']=ET.tostring(ct,encoding='utf-8',xml_declaration=True)
    ET.register_namespace('','http://schemas.microsoft.com/3dmanufacturing/core/2015/02')
    contents['Metadata/thumbnail.png']=(OUT/'preview.png').read_bytes()
    temp=path.with_suffix('.tmp')
    with ZipFile(temp,'w',ZIP_DEFLATED) as z:
        for n,b in contents.items(): z.writestr(n,b)
    temp.replace(path)

def normalize_package_xml(path):
    with ZipFile(path) as z: contents={n:z.read(n) for n in z.namelist()}
    for name in list(contents):
        if name.endswith('.rels') or name=='[Content_Types].xml':
            root=ET.fromstring(contents[name]); namespace=root.tag.split('}')[0][1:]
            ET.register_namespace('',namespace)
            contents[name]=ET.tostring(root,encoding='utf-8',xml_declaration=True)
    ET.register_namespace('','http://schemas.microsoft.com/3dmanufacturing/core/2015/02')
    temp=path.with_suffix('.tmp')
    with ZipFile(temp,'w',ZIP_DEFLATED) as z:
        for n,b in contents.items():z.writestr(n,b)
    temp.replace(path)

def main():
    (OUT/'README_列印說明.txt').write_text(README,encoding='utf-8-sig')
    source=OUT/'source'; (source/'scripts').mkdir(parents=True,exist_ok=True)
    for path in (ROOT/'scripts').glob('*.py'):
        if path.name!='package_delivery.py':shutil.copy2(path,source/'scripts'/path.name)
    (source/'requirements.txt').write_text('numpy==2.5.4\nscipy==1.16.3\nscikit-image==0.25.2\ntrimesh==5.2.1\nmanifold3d==3.5.5\nshapely==2.2.0\nmapbox-earcut==2.1.0\nlib3mf==2.5.0\npyvista==0.49.2\nvtk==9.7.2\nPillow==13.0.0\nmatplotlib==3.10.6\n',encoding='utf-8')
    slice_report=json.loads((ROOT/'build/slice_check/slice_report.json').read_text(encoding='utf-8'))
    for r in slice_report['results']: r.pop('estimates',None)
    (OUT/'slice_check.json').write_text(json.dumps(slice_report,ensure_ascii=False,indent=2),encoding='utf-8')
    add_thumbnail(OUT/'Capoo_Muyu_Color.3mf')
    for path in OUT.glob('*.3mf'):normalize_package_xml(path)
    thumb_check=validate_3mf(OUT/'Capoo_Muyu_Color.3mf')
    geometry_report=json.loads((OUT/'validation.json').read_text(encoding='utf-8'))
    geometry_report['three_mf']=thumb_check
    geometry_report['three_mf_validation_file']='Capoo_Muyu_Color.3mf'
    (OUT/'validation.json').write_text(json.dumps(geometry_report,indent=2),encoding='utf-8')
    # Include hashes so the validated files are unambiguously identified.
    old_previews={f'{stem}_v{version}.{extension}' for stem in ['preview','body_detail'] for version in range(1,6) for extension in ['png','json']}
    files=[p for p in OUT.rglob('*') if p.is_file() and p.suffix not in ['.zip','.pyc'] and p.name not in old_previews|{'SHA256SUMS.txt','render_manifest_v5.json','bilateral_symmetry_v5.json'}]
    checks='\n'.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(OUT).as_posix() for p in sorted(files))+'\n'
    (OUT/'SHA256SUMS.txt').write_text(checks,encoding='utf-8')
    files.append(OUT/'SHA256SUMS.txt')
    archive=OUT/'Capoo_Muyu_Print_Package_v6.zip'
    with ZipFile(archive,'w',ZIP_DEFLATED,compresslevel=8) as z:
        for p in sorted(files):z.write(p,p.relative_to(OUT).as_posix())
    with ZipFile(archive) as z: assert z.testzip() is None
    shutil.copy2(archive,OUT/'Capoo_Muyu_Print_Package.zip')
    print(json.dumps({'archive':str(archive),'bytes':archive.stat().st_size,'file_count':len(files),'thumbnail_3mf_valid':True},indent=2))

if __name__=='__main__':main()
