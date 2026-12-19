"""在源码、仓库克隆或交付目录检查入口、资源与文件摘要。只读，不启动服务，不联网。"""
from pathlib import Path
from html.parser import HTMLParser
from hashlib import sha256
import json
import sys
from editions import EDITION, FEATURES, default_port

ROOT = Path(__file__).resolve().parent

class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = set()

    def handle_starttag(self, tag, attrs):
        if tag not in ('link', 'script', 'img'):
            return
        attr = 'href' if tag == 'link' else 'src'
        href = dict(attrs).get(attr, '')
        if href.startswith('/'):
            self.refs.add(href[1:])

def require(ok, label):
    if not ok:
        raise RuntimeError('检查失败：' + str(label))

def verify():
    page = Assets()
    page.feed((ROOT / 'plus.html').read_text(encoding='utf8'))
    for name in page.refs:
        require((ROOT / name).is_file(), name)
    for name in ('escrow', 'diary', 'credit'):
        for suffix in ('.js', '.css'):
            require(((name+suffix) in page.refs) == (name in FEATURES[EDITION]), name + suffix)
    require({'pilot.js','market.js','enterprise.js'} <= page.refs, '用户端与企业端入口')
    if 'diary' in FEATURES[EDITION]:
        require((ROOT / 'diary-pet.svg').is_file(), '#16 日记专属插画')
    if EDITION in ('11', 'all'):
        require('credit' in FEATURES[EDITION], '#11 双向评价')
        for name in ('message.schema.json', 'rider.png', 'rice.png', 'menu.png'):
            require((ROOT / name).is_file(), name)
    if EDITION in ('11', '15', 'all'):
        users = json.loads((ROOT / 'classmates.json').read_text(encoding='utf8'))
        require(len({x['id'] for x in users}) >= 20, '至少 20 个虚构同学')
        require(all(x['trait'] and x['free'] and x['building'] for x in users), '角色资料')
    print('PASS', EDITION, '资源',len(page.refs),'模块',','.join(sorted(FEATURES[EDITION])), '演示端口',default_port(True))
    folder = ROOT.parent
    listing = folder / 'SHA256SUMS.txt'
    if '--source-only' in sys.argv:
        return
    if ROOT.name != '源码' or not listing.exists():
        print('源码自检完成。独立克隆不检查发布包。')
        return
    records = listing.read_text(encoding='utf-8-sig').splitlines()
    found = set()
    for line in records:
        expected, rel = line.split('  ',1)
        p = (folder / rel).resolve()
        require(p.is_relative_to(folder) and p.is_file(), rel)
        require(sha256(p.read_bytes()).hexdigest()==expected, rel+' 内容发生变化')
        found.add(rel)
    must = {'TuntunONE.exe','一页说明.html','TuntunONE.bundle','源码/edition.json','源码/market.js','00-运行说明.md','比赛核查.md'}
    must.update(f'{i:02}.png' for i in range(1,6))
    if EDITION in ('11','all'):must.update({'消息协议.md','message.schema.json'})
    if EDITION in ('13','all'):must.add('状态流转图.html')
    if EDITION in ('14','all'):must.add('信用规则一页.html')
    if EDITION in ('16','all'):
        require(len([x for x in found if x.startswith('日记样例') and x.endswith('.png')])==3,'三份日记样例')
    require(not (must-found), sorted(must-found))
    print('PASS SHA256',len(found),'份文件（不含校验表本身与外部 ZIP）')

if __name__ == '__main__':
    verify()



