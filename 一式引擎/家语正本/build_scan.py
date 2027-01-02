#!/usr/bin/env python3.11
# 从外挂词表文件生成 scan_slot.s 的 WL 段并汇编出 scan_slot.bin
# 词典外挂、不改解释器逻辑：这里只重新生成数据段 WL，代码段一字不动
import sys, subprocess, os

W = os.path.dirname(os.path.abspath(__file__))
WL_FILE = os.path.join(W, '词表.txt')
# 全书目录无本地词表副本时，只读回退到全书正本；真实填词仍在隔离目录用副本跑，绝不写正本。
if not os.path.exists(WL_FILE):
    WL_FILE = os.path.normpath(os.path.join(W, '..', '源码正本', '词表.txt'))
TPL = os.path.join(W, 'scan_slot.tpl.s')
OUT_S = os.path.join(W, 'scan_slot.s')
OUT_BIN = os.path.join(W, 'scan_slot.bin')

def load_words():
    ws = []
    for line in open(WL_FILE, encoding='utf-8'):
        w = line.rstrip('\n')
        if w and w not in ws:
            ws.append(w)
    return ws

def wl_bytes(words):
    out = bytearray()
    for w in words:
        out += w.encode('utf-8') + b'\x00'
    out += b'\x00'  # end sentinel
    return bytes(out)

def gen_wl_asm(words):
    b = wl_bytes(words)
    lines = ['WL:']
    # 每行一个词的可读注释 + 原始字节
    for w in words:
        hx = ','.join('0x%02x' % x for x in w.encode('utf-8'))
        lines.append('    .byte %s, 0   # %s' % (hx, w))
    lines.append('    .byte 0        # end')
    return '\n'.join(lines), len(b)

def main():
    words = load_words()
    # 用模板：模板里 WL 段用占位标记
    tpl = open(TPL, encoding='utf-8').read()
    wl_asm, wl_len = gen_wl_asm(words)
    src = tpl.replace('@@WL_SECTION@@', wl_asm)
    open(OUT_S, 'w', encoding='utf-8').write(src)
    r1 = subprocess.run(['as', '--64', '-o', OUT_S+'.o', OUT_S], capture_output=True, text=True)
    if r1.returncode:
        print('汇编失败:', r1.stderr); sys.exit(1)
    subprocess.run(['objcopy', '-O', 'binary', '--only-section=.text', OUT_S+'.o', OUT_BIN], check=True)
    subprocess.run(['gcc', '-O0', '-o', os.path.join(W,'test_scan2'), os.path.join(W,'test_scan2.c')], check=True, cwd=W)
    print('词表 %d 词, WL段 %dB, 机器码 %dB' % (len(words), wl_len, os.path.getsize(OUT_BIN)))

if __name__ == '__main__':
    main()
