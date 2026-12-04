"""Produce review pages and contact sheets without writing into the release tree."""

import argparse
from pathlib import Path

import fitz
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]


def review(pdf, folder):
    folder.mkdir(parents=True,exist_ok=True)
    pages=[]
    with fitz.open(pdf) as doc:
        for i,p in enumerate(doc,1):
            if abs(p.rect.width-595.28)>2 or abs(p.rect.height-841.89)>2:
                raise ValueError(f'Not portrait A4: {pdf.name}, page {i}')
            if not p.get_text().strip():
                raise ValueError(f'Blank or image-only page: {pdf.name}, page {i}')
            pix=p.get_pixmap(matrix=fitz.Matrix(1.25,1.25),alpha=False)
            img=Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
            img.save(folder/f'page-{i:02}.png')
            img.thumbnail((245,347))
            pages.append(img)
    for start in range(0,len(pages),12):
        batch=pages[start:start+12];sheet=Image.new('RGB',(1020,375*((len(batch)+3)//4)), '#e3ece8')
        draw=ImageDraw.Draw(sheet)
        for i,img in enumerate(batch):
            x=5+i%4*255;y=i//4*375+21
            sheet.paste(img,(x,y));draw.text((x+4,y-15),str(start+i+1),fill='#173246')
        sheet.save(folder/f'sheet-{start//12+1:02}.png')
    print(f'{pdf.name}: {len(pages)} A4 pages')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--word-proof',type=Path)
    args=ap.parse_args()
    out=ROOT/'.build/qa/publication'
    for pdf in sorted((ROOT/'reports').glob('*.pdf')):
        review(pdf,out/pdf.stem)
    for name in ('executive-summary','figure-atlas','methods','quality-report'):
        review(ROOT/'docs/supplements'/f'{name}.pdf',out/name)
    if args.word_proof:
        review(args.word_proof,out/'word')


if __name__=='__main__':
    main()
