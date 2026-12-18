import re
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor

BASE_DIR = Path(__file__).resolve().parent
folder_path = BASE_DIR / "cross_island_8_25_T40_phaseB_ports_fc4_tp1_figs"
output_pptx = BASE_DIR / "cross_island_8_25_T40.pptx"

pattern = re.compile(r".*_(\d+)_t(\d+)_t(\d+)\.(png|jpg|jpeg)$", re.IGNORECASE)

matched = []
for p in folder_path.iterdir():
    if p.is_file():
        m = pattern.match(p.name)
        if m:
            sheet_idx = int(m.group(1))
            tick_start = int(m.group(2))
            tick_end = int(m.group(3))
            matched.append((sheet_idx, tick_start, tick_end, p))

# 依 sheet 編號排序（01 -> 12）
matched.sort(key=lambda item: item[0])

prs = Presentation()
prs.slide_width = Inches(13.333)  # 16:9 寬螢幕
prs.slide_height = Inches(7.5)
blank_layout = prs.slide_layouts[6]

# 圖片可擺放區域（上方留 0.45 吋給標題/標註，底部留 0.35 吋）
left_margin = Inches(0.6)
top_margin = Inches(0.5)
max_w = Inches(12.133)
max_h = Inches(6.55)

for sheet_idx, tick_start, tick_end, img_path in matched:
    slide = prs.slides.add_slide(blank_layout)

    # 頂部簡潔標註（如：Sheet 01 | Ticks 00–03）
    tb = slide.shapes.add_textbox(Inches(0.6), Inches(0.1), Inches(12.133), Inches(0.35))
    tf = tb.text_frame
    tf.word_wrap = True
    p_run = tf.paragraphs[0].add_run()
    p_run.text = f"Cross-Island 8/25 Exact SAT T*=40 | Panel {sheet_idx:02d}/10 | Ticks {tick_start:02d}–{tick_end:02d}"
    p_run.font.size = Pt(14)
    p_run.font.bold = True
    p_run.font.color.rgb = RGBColor(0x0F, 0x25, 0x37)

    # 等比例縮放並置中放入圖片
    pic = slide.shapes.add_picture(str(img_path), left_margin, top_margin)
    orig_w, orig_h = pic.width, pic.height

    scale = min(max_w / orig_w, max_h / orig_h)
    new_w = int(orig_w * scale)
    new_h = int(orig_h * scale)

    pic.width = new_w
    pic.height = new_h
    pic.left = int((prs.slide_width - new_w) / 2)
    pic.top = int(top_margin + (max_h - new_h) / 2)

prs.save(str(output_pptx))
print(f"完成！共建立 {len(matched)} 頁投影片，儲存於：{output_pptx}")