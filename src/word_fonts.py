"""Embed fonts through Microsoft Word while preserving the original document parts."""

from io import BytesIO
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from uuid import UUID
from zipfile import ZipFile, ZIP_DEFLATED

from fontTools.ttLib import TTFont
from lxml import etree as ET

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
RID = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
TABLE = 'word/fontTable.xml'
RELS = 'word/_rels/fontTable.xml.rels'
SETTINGS = 'word/settings.xml'
TYPES = '[Content_Types].xml'


def _xml(element):
    return ET.tostring(element, encoding='UTF-8', xml_declaration=True, standalone=True)


def embedded_faces(path, *, study=False):
    """Verify the actual font payloads, including the keys and referenced parts."""
    with ZipFile(path) as package:
        settings = ET.fromstring(package.read(SETTINGS))
        for option in ('embedTrueTypeFonts', 'embedSystemFonts'):
            flag = settings.find(W + option)
            if flag is None or flag.get(W+'val', '1') in ('0', 'false', 'off'):
                raise ValueError(f'Missing {option} in {path}')
        fonts = ET.fromstring(package.read(TABLE))
        links = {node.get('Id'): node.get('Target') for node in ET.fromstring(package.read(RELS))}
        faces = set()
        for node in fonts.iter():
            if RID not in node.attrib:
                continue
            payload = package.read('word/' + links[node.get(RID)])
            mask = UUID(node.get(W+'fontKey')).bytes[::-1] * 2
            header = bytes(x ^ y for x, y in zip(payload, mask))
            with TTFont(BytesIO(header + payload[32:]), lazy=True) as face:
                faces.add(face['name'].getDebugName(6))
        required = {'SimSun', 'SimHei', 'TimesNewRomanPSMT', 'Calibri-Bold'}
        required.update({'CambriaMath', 'TimesNewRomanPS-BoldMT', 'Cambria'} if study else {'Arial-BoldMT'})
        if required - faces:
            raise ValueError(f'{path}: missing embedded faces {sorted(required-faces)}')
        return faces


def embed_fonts(path, app, *, study=False):
    """Word may also change styles, revisions and fields on save. Copy only its font parts."""
    path = Path(path).resolve()
    with TemporaryDirectory(dir=path.parent) as folder:
        donor = Path(folder)/'fonts.docx'
        staged = Path(folder)/'embedded.docx'
        shutil.copyfile(path, donor)
        doc = app.Documents.Open(str(donor), ReadOnly=False, AddToRecentFiles=False, Visible=False)
        try:
            doc.EmbedTrueTypeFonts = True
            doc.DoNotEmbedSystemFonts = False
            doc.SaveSubsetFonts = False
            doc.Save()
        finally:
            doc.Close(False)
        with ZipFile(donor) as saved, ZipFile(path) as source, ZipFile(staged, 'w', ZIP_DEFLATED) as out:
            # Word can write an unused, zero-byte font for an alias. Include only
            # faces actually referenced by the final font table.
            fonts = ET.fromstring(saved.read(TABLE))
            used = {node.get(RID) for node in fonts.iter() if RID in node.attrib}
            rels = ET.fromstring(saved.read(RELS))
            for link in list(rels):
                if link.get('Id') not in used:
                    rels.remove(link)
                    continue
                name = 'word/' + link.get('Target')
                out.writestr(name, saved.read(name))
            settings = ET.fromstring(source.read(SETTINGS))
            for key in ('embedTrueTypeFonts', 'embedSystemFonts', 'saveSubsetFonts'):
                for old in settings.findall(W+key):
                    settings.remove(old)
            zoom = settings.find(W+'zoom')
            at = settings.index(zoom)+1 if zoom is not None else 0
            settings.insert(at, ET.Element(W+'embedTrueTypeFonts'))
            settings.insert(at+1, ET.Element(W+'embedSystemFonts'))
            types = ET.fromstring(source.read(TYPES))
            for item in list(types):
                if item.get('Extension') == 'odttf' or item.get('PartName','').startswith('/word/fonts/'):
                    types.remove(item)
            for item in ET.fromstring(saved.read(TYPES)):
                if item.get('Extension') == 'odttf':
                    types.insert(0, item)
            changes = {TABLE: saved.read(TABLE), RELS: _xml(rels),
                       SETTINGS: _xml(settings), TYPES: _xml(types)}
            for name in source.namelist():
                if not name.startswith('word/fonts/') and name not in changes:
                    out.writestr(name, source.read(name))
            for name, data in changes.items():
                out.writestr(name, data)
        faces = embedded_faces(staged, study=study)
        staged.replace(path)
        return faces
