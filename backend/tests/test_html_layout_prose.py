from app.parsers.html import parse_html

def test_winners_in_layout_table_are_preserved_with_nested_metadata():
 data='<html><body><table><tr><td><p>三、中标信息</p><p>供应商名称：真实公司甲</p><table><tr><td>名称</td><td>品牌</td></tr><tr><td>设备甲</td><td>品牌甲</td></tr></table><p>供应商名称：真实公司乙</p></td></tr></table></body></html>'
 text='\n'.join(f.text for f in parse_html(data.encode()).fragments)
 assert '真实公司甲' in text and '真实公司乙' in text and '设备甲' in text
 assert text.count('设备甲')==1

def test_direct_div_and_span_prose_is_not_lost_beside_tables():
 data='<div>供应商名称：<span>真实公司</span><table><tr><td>名称</td><td>品牌</td></tr><tr><td>设备</td><td>品牌</td></tr></table></div>'
 fs=parse_html(data.encode()).fragments
 assert any('真实公司' in f.text for f in fs)
 assert sum('设备' in f.text for f in fs)==1
