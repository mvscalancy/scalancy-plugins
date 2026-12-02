# engine.py — moteur Excel générique du plugin Business plan guidé (méthode Scalancy)
# Usage : from engine import * ; ax = Axis(dt.date(2026,10,1), 39) ; wb = new_wb() ; H = Hyp(wb, 'CLIENT · Hypothèses') ; ca = TS(wb, ax, 'CA', 'CLIENT · CA', H.ref('start'))
import datetime as dt
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter as L
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.comments import Comment
import re, unicodedata

NO_NOTE = {}  # lignes sans commentaire : finalize les liste, il ne doit en rester aucune
VALIDE_PAR = 'Utilisateur'  # nom de celui qui valide, repris dans le Journal (le générateur peut écrire engine.VALIDE_PAR = '…')


def slug(s):
    """Texte sans accent ni espace, pour les noms définis (ex. « Worst case » → worst_case)."""
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode()
    return re.sub(r'[^A-Za-z0-9]+', '_', s).strip('_').lower() or 'x'

FONT = 'Aptos Narrow'
NUM, NUM1, NUM2 = '#,##0;(#,##0);"-"', '#,##0.0;(#,##0.0);"-"', '#,##0.00;(#,##0.00);"-"'
PCT, DATEF, DATEL = '0.0%', 'mmm-yy', 'dd/mm/yyyy'
F_SECTION = PatternFill('solid', fgColor='1D1D20')
F_SUB = PatternFill('solid', fgColor='FFD585')
F_MARGIN = PatternFill('solid', fgColor='EDEDED')
F_HYP = PatternFill('solid', fgColor='FAF7C2')
BLUE, GREEN, BLACK, WHITE, GREY = '0000FF', '008000', '000000', 'FFFFFF', '7F7F7F'


def font(color=BLACK, bold=False, italic=False, size=10):
    return Font(name=FONT, color=color, bold=bold, italic=italic, size=size)


def new_wb():
    wb = Workbook()
    wb.remove(wb.active)
    return wb


class Axis:
    """A-D libellés, E vide, puis années (FY), une colonne vide, trimestres, une colonne vide, mois."""

    def __init__(self, start, months):
        self.start, self.n = start, months
        ys = sorted({(start.year * 12 + start.month - 1 + i) // 12 for i in range(months)})
        qs = []
        for i in range(months):
            k = start.year * 12 + start.month - 1 + i
            q = (k // 12, (k % 12) // 3 + 1)
            if q not in qs:
                qs.append(q)
        self.FY = list(range(6, 6 + len(ys)))
        q0 = self.FY[-1] + 2
        self.QC = list(range(q0, q0 + len(qs)))
        m0 = self.QC[-1] + 2
        self.MC = list(range(m0, m0 + months))
        self.FM, self.LM, self.LAST = L(m0), L(m0 + months - 1), m0 + months - 1


class Hyp:
    """Onglet Hypothèses : B libellé, C.. valeurs, L unité, M source (commence par l'étiquette d'origine)."""

    def __init__(self, wb, title, name='Hypothèses', prefix='h_'):
        """Chaque hypothèse reçoit un nom défini clair (préfixe de l'onglet + clé explicite, ex. h_rythme_ae_direct),
        utilisé dans les formules ; une table : un nom par cellule (clé_entête) et un pour la ligne entière."""
        ws = wb.create_sheet(name)
        self.wb, self.ws, self.r, self.reg, self.names, self.hdr = wb, ws, 5, {}, {}, None
        self.name, self.prefix = name, prefix
        ws.sheet_view.showGridLines = False
        ws['B1'] = title
        ws['B1'].font = font(bold=True, size=14)
        ws['B2'] = ('Seules constantes du fichier (fond jaune, texte bleu). La colonne Source commence par l\'étiquette '
                    'd\'origine : [Données] [Fondateurs] [Toi] [Méthode] [Adapté] [Repère] [À valider].')
        ws['B2'].font = font(GREY, italic=True)
        for c, hd in zip('BCLMN', ['Hypothèse', 'Valeur', 'Unité', 'Source / commentaire', 'Nom dans les formules']):
            ws[f'{c}4'] = hd
            ws[f'{c}4'].font = font(bold=True)
        for k, w in {'A': 2, 'B': 58, 'C': 14, 'D': 14, 'E': 14, 'F': 14, 'G': 14, 'H': 12, 'I': 12, 'J': 12,
                     'K': 12, 'L': 16, 'M': 110, 'N': 46}.items():
            ws.column_dimensions[k].width = w
        ws.freeze_panes = 'C5'

    def section(self, title):
        if self.r > 5:
            self.r += 1  # une ligne vide avant chaque section, pour aérer
        self.hdr = None
        self.ws.cell(self.r, 2, title)
        for c in range(2, 15):
            self.ws.cell(self.r, c).fill = F_SECTION
            self.ws.cell(self.r, c).font = font(WHITE, bold=True)
        self.r += 1

    def sub(self, title):
        self.ws.cell(self.r, 2, title).font = font(bold=True)
        self.r += 1

    def header(self, labels, start='C'):
        self.hdr = list(labels)  # les en-têtes nomment aussi les cellules de la table
        for i, lab in enumerate(labels):
            cell = self.ws.cell(self.r, ord(start) - 64 + i, lab)
            cell.font = font(bold=True)
            cell.alignment = Alignment(horizontal='center')
        self.r += 1

    def val(self, key, label, values, unit='', source='', fmt=NUM, calc=False):
        """Une hypothèse (ou une ligne de table si values est une liste). calc=True : formule, pas une constante."""
        ws, r = self.ws, self.r
        ws.cell(r, 2, label).font = font()
        values = values if isinstance(values, (list, tuple)) else [values]
        cols = [chr(ord('C') + i) for i in range(len(values))]
        for col, v in zip(cols, values):
            cell = ws[f'{col}{r}']
            cell.value = v
            cell.number_format = fmt
            if calc:
                cell.font = font(GREEN if isinstance(v, str) and '!' in v else BLACK)
            else:
                cell.font, cell.fill = font(BLUE), F_HYP
        ws.cell(r, 12, unit).font = font(GREY)
        ws.cell(r, 13, source).font = font()
        self.reg[key] = (r, cols)
        base = self.prefix + key
        if len(values) == 1:
            names = {None: base, cols[0]: base, 'rng': base}
            self._name(base, f'${cols[0]}${r}')
            shown = base
        else:
            labs = self.hdr if self.hdr and len(self.hdr) >= len(values) else [chr(97 + i) for i in range(len(values))]
            names = {col: f'{base}_{slug(lab)}' for col, lab in zip(cols, labs)}
            for col in cols:
                self._name(names[col], f'${col}${r}')
            names[None], names['rng'] = names[cols[0]], base
            self._name(base, f'${cols[0]}${r}:${cols[-1]}${r}')
            shown = f'{base} (plage) · ' + ', '.join(names[c] for c in cols)
        self.names[key] = names
        ws.cell(r, 14, shown).font = font(GREY)
        self.r += 1
        return r

    def _name(self, name, ref):
        assert name not in self.wb.defined_names, f'nom déjà pris : {name}'
        self.wb.defined_names[name] = DefinedName(name, attr_text=f"'{self.name}'!{ref}")

    def ref(self, key, col=None, local=False):
        """Nom défini de l'hypothèse, ou de la cellule col d'une table (ex. ref('mix', 'D'))."""
        return self.names[key][col] if col else self.names[key][None]

    def rng(self, key, local=False):
        """Nom défini de la ligne entière d'une table (SUMPRODUCT, INDEX, COUNTIFS)."""
        return self.names[key]['rng']


class TS:
    """Onglet temporel. Ligne 1 : statut et total des contrôles (D1) ; lignes 2-5 : contrôles mensuels ;
    lignes 7-10 : année, période, fin de période, index du mois ; contenu à partir de la ligne 12."""

    def __init__(self, wb, ax, title, heading, start_ref, intro=''):
        self.ws, self.ax, self.title, self.rows, self.r = wb.create_sheet(title), ax, title, {}, 12
        ws, FM, LM = self.ws, ax.FM, ax.LM
        ws.sheet_view.showGridLines = False
        ws['A1'], ws['B1'], ws['C1'] = 'Check →', '=IF(ABS($D$1)<0.01,"OK","KO")', heading
        ws['D1'] = f'=SUMPRODUCT(ABS(${FM}$2:${LM}$5))'
        ws['A1'].font, ws['B1'].font, ws['C1'].font, ws['D1'].font = (font(GREY, italic=True), font(bold=True),
                                                                      font(bold=True, size=14), font(bold=True))
        ws['D1'].number_format = NUM2
        ws['C6'] = intro
        ws['C6'].font = font(GREY, italic=True)
        for r, lab in ((7, 'Année'), (8, 'Période'), (9, 'Fin de période'), (10, 'Index du mois')):
            ws.cell(r, 3, lab).font = font(GREY, italic=True)
        ws['A7'], ws['B7'] = 'Nature', 'Fonction'
        for i, c in enumerate(ax.MC):
            cl, pl = L(c), L(c - 1)
            ws.cell(9, c, f'=EOMONTH({start_ref},0)' if i == 0 else f'=EOMONTH({pl}9,1)')
            ws.cell(7, c, f'=YEAR({cl}9)')
            ws.cell(8, c, f'="Q"&ROUNDUP(MONTH({cl}9)/3,0)')
            ws.cell(10, c, 1 if i == 0 else f'={pl}10+1')
        for i, c in enumerate(ax.FY):
            cl, pl = L(c), L(c - 1)
            ws.cell(9, c, f'=DATE(YEAR(${FM}$9),12,31)' if i == 0 else f'=DATE(YEAR({pl}9)+1,12,31)')
            ws.cell(7, c, f'=YEAR({cl}9)')
            ws.cell(8, c, 'FY')
        for i, c in enumerate(ax.QC):
            cl, pl = L(c), L(c - 1)
            ws.cell(9, c, f'=EOMONTH(${FM}$9,MOD(3-MONTH(${FM}$9),3))' if i == 0 else f'=EOMONTH({pl}9,3)')
            ws.cell(7, c, f'=YEAR({cl}9)')
            ws.cell(8, c, f'="Q"&ROUNDUP(MONTH({cl}9)/3,0)')
        for c in ax.FY + ax.QC + ax.MC:
            for r in (7, 8, 9, 10):
                ws.cell(r, c).font = font(GREY if r == 10 else BLACK, bold=r in (7, 8))
                ws.cell(r, c).alignment = Alignment(horizontal='right')
            ws.cell(9, c).number_format = DATEF
        for k, w in {'A': 11, 'B': 15, 'C': 52, 'D': 22, 'E': 2}.items():
            ws.column_dimensions[k].width = w
        for c in ax.FY + ax.QC + ax.MC:
            ws.column_dimensions[L(c)].width = 12 if c in ax.FY else (11 if c in ax.QC else 10)
        ws.column_dimensions[L(ax.FY[-1] + 1)].width = 2
        ws.column_dimensions[L(ax.QC[-1] + 1)].width = 2
        ws.column_dimensions.group(L(ax.FY[0]), L(ax.FY[-1]), outline_level=1, hidden=False)  # années repliables
        ws.column_dimensions.group(L(ax.QC[0]), L(ax.QC[-1]), outline_level=1, hidden=False)
        ws.column_dimensions.group(FM, LM, outline_level=1, hidden=False)
        ws.freeze_panes = 'F11'

    def section(self, title):
        if self.r > 12:
            self.r += 1  # une ligne vide avant chaque section, pour aérer
        for c in range(1, self.ax.LAST + 1):
            self.ws.cell(self.r, c).fill = F_SECTION
            self.ws.cell(self.r, c).font = font(WHITE, bold=True)
        self.ws.cell(self.r, 3, title)
        self.r += 1

    def sub(self, title):
        self.ws.cell(self.r, 3, title).font = font(bold=True)
        self.r += 1

    def note(self, text):
        self.ws.cell(self.r, 3, text).font = font(GREY, italic=True)
        self.r += 1

    def explain(self, r, note, label=None):
        """Commentaire en langage naturel sur le libellé (colonne C) de la ligne r : d'où vient la ligne et comment elle est calculée."""
        if not note:
            NO_NOTE[(self.title, r)] = f'{self.title} · {label or r}'
            return
        NO_NOTE.pop((self.title, r), None)
        cm = Comment(note, 'Business plan')
        cm.width, cm.height = 380, 150
        self.ws.cell(r, 3).comment = cm

    def row(self, key, code, seg, label, unit, fn, kind='flow', fmt=NUM, style=None, agg=None, note=None):
        """fn(c, p, i) -> formule sans '=' pour le mois en colonne c (p = mois précédent, None au premier mois).
        kind : flow (somme des mois) · stock (dernier mois) · open (premier mois) · ratio (agg(c, p) partout) · none.
        note (obligatoire) : commentaire du libellé, en langage naturel : d'où vient la ligne et comment elle est calculée."""
        ws, ax, r = self.ws, self.ax, self.r
        self.rows[key] = r
        self.explain(r, note, label)
        for c, v in ((1, code), (2, seg), (3, label), (4, unit)):
            ws.cell(r, c, v or None)
        for i, c in enumerate(ax.MC):
            f = fn(L(c), L(c - 1) if i else None, i)
            ws.cell(r, c, f if isinstance(f, (int, float)) else '=' + f)
        rng = f'${ax.FM}{r}:${ax.LM}{r}'
        for c in ax.FY + ax.QC:
            cl, isq = L(c), c in ax.QC
            if kind == 'flow':
                f = (f'=SUMPRODUCT((${ax.FM}$7:${ax.LM}$7={cl}$7)*(${ax.FM}$8:${ax.LM}$8={cl}$8)*{rng})' if isq
                     else f'=SUMPRODUCT((${ax.FM}$7:${ax.LM}$7={cl}$7)*{rng})')
            elif kind == 'stock':
                f = f'=INDEX({rng},MATCH({cl}$9,${ax.FM}$9:${ax.LM}$9,0))'
            elif kind == 'open':
                first = f'MAX(EOMONTH({cl}$9,-2),${ax.FM}$9)' if isq else f'MAX(EOMONTH(DATE({cl}$7,1,1),0),${ax.FM}$9)'
                f = f'=INDEX({rng},MATCH({first},${ax.FM}$9:${ax.LM}$9,0))'
            elif kind == 'ratio':
                grp = ax.QC if isq else ax.FY
                f = '=' + agg(cl, L(c - 1) if c != grp[0] else None)
            else:
                f = None
            ws.cell(r, c, f)
        fill = {'sub': F_SUB, 'margin': F_MARGIN}.get(style)
        for c in range(1, ax.LAST + 1):
            cell = ws.cell(r, c)
            if c >= 6:
                cell.number_format = fmt
                v = cell.value
                cell.font = font(GREEN if isinstance(v, str) and '!' in v else BLACK,
                                 bold=style in ('sub', 'margin'), italic=style == 'info')
            else:
                cell.font = font(GREY if c in (1, 2, 4) else BLACK, bold=style in ('sub', 'margin') and c == 3,
                                 italic=style == 'info')
            if fill:
                cell.fill = fill
        self.r += 1
        return r

    def control(self, idx, label, fn):
        """Contrôle n° idx (1 à 4) en ligne idx+1 ; doit valoir 0 chaque mois."""
        r = idx + 1
        self.ws.cell(r, 3, ('Contrôles (doivent être nuls) : ' if idx == 1 else '') + label).font = font(GREY, italic=True)
        for i, c in enumerate(self.ax.MC):
            cell = self.ws.cell(r, c, '=' + fn(L(c), L(c - 1) if i else None, i))
            cell.number_format, cell.font = NUM2, font(GREY, italic=True)

    def R(self, key):
        return self.rows[key]

    # ---------- briques de formules ----------
    def lagged(self, key, lag, c):
        """Valeur de la ligne key décalée de lag mois (lag : nombre ou référence)."""
        r = self.R(key)
        return f'IF({c}$10>{lag},INDEX(${self.ax.FM}{r}:${self.ax.LM}{r},{c}$10-{lag}),0)'

    def cohort(self, key_new, c, factor, unit_value='1', start=None, step=None, mx=None):
        """Somme des cohortes : nouvelles unités du mois m × factor^(âge) × valeur(âge).
        Avec start/step/mx : valeur(âge) = min(mx, start + ent(âge/step)) (ex. agents ou modules par client)."""
        r, FM = self.R(key_new), self.ax.FM
        age = f'({c}$10-${FM}$10:{c}$10)'
        if start is None:
            return f'SUMPRODUCT(${FM}{r}:{c}{r},POWER({factor},{age}))*{unit_value}'
        a = f'({start}+INT({age}/{step}))'
        return f'SUMPRODUCT(${FM}{r}:{c}{r},POWER({factor},{age}),({a}+{mx}-ABS({a}-{mx}))/2)*{unit_value}'

    def in_month(self, dates_rng, c):
        """Critères COUNTIFS/SUMIFS : dates de la plage tombant dans le mois de la colonne c."""
        return f'{dates_rng},">"&EOMONTH({c}$9,-1),{dates_rng},"<="&{c}$9'

    def from_date(self, date_ref, c):
        """1 à partir du mois de date_ref, 0 avant."""
        return f'IF({c}$9>=EOMONTH({date_ref},0),1,0)'


def aggregator_row(ts, key, src_title, code, seg, label, unit='€', style=None, note=None):
    """Ligne d'agrégateur (P&L, Cash flow) : SUMIFS sur les colonnes A et B d'un onglet de travail, toutes colonnes."""
    src = f"'{src_title}'" if any(ch in src_title for ch in ' &') else src_title
    note = note or f"Somme des lignes codées {code} (fonction ou segment {seg}) de l'onglet {src_title}."
    r = ts.row(key, code, seg, label, unit, lambda c, p, i: '0', style=style, note=note)
    for c in ts.ax.FY + ts.ax.QC + ts.ax.MC:
        cl = L(c)
        ts.ws.cell(r, c, f'=SUMIFS({src}!{cl}$11:{cl}$1500,{src}!$A$11:$A$1500,$A{r},{src}!$B$11:$B$1500,$B{r})')
        ts.ws.cell(r, c).font = font(GREEN, bold=style == 'sub')
    return r


def check_sheet(wb, title, tabs):
    ws = wb.create_sheet('Check')
    ws.sheet_view.showGridLines = False
    ws['B1'] = title
    ws['B1'].font = font(bold=True, size=14)
    for i, hd in enumerate(['Onglet', 'Total des contrôles', 'Statut']):
        ws.cell(4, 2 + i, hd).font = font(bold=True)
    for i, t in enumerate(tabs):
        r = 5 + i
        ref = f"'{t}'!$D$1" if any(ch in t for ch in ' &') else f'{t}!$D$1'
        ws.cell(r, 2, t).font = font()
        ws.cell(r, 3, f'={ref}').font = font(GREEN)
        ws.cell(r, 3).number_format = NUM2
        ws.cell(r, 4, f'=IF(ABS(C{r})<0.01,"OK","KO")').font = font(bold=True)
    rt = 5 + len(tabs)
    ws.cell(rt, 2, 'Total').font = font(bold=True)
    ws.cell(rt, 3, f'=SUM(C5:C{rt - 1})').number_format = NUM2
    ws.cell(rt, 4, f'=IF(ABS(C{rt})<0.01,"OK","KO")').font = font(bold=True)
    for c in range(2, 5):
        ws.cell(rt, c).fill = F_SUB
    for k, w in {'A': 2, 'B': 22, 'C': 20, 'D': 10}.items():
        ws.column_dimensions[k].width = w
    return ws


def journal_sheet(wb, title, entries, date):
    """entries : (chapitre, sujet, choix, origine, pourquoi, pilote, statut)."""
    ws = wb.create_sheet('Journal des choix')
    ws.sheet_view.showGridLines = False
    ws['A1'] = title
    ws['A1'].font = font(bold=True, size=14)
    cols = ['N°', 'Chapitre', 'Sujet', 'Choix retenu', 'Origine', 'Pourquoi', 'Ce que ça pilote', 'Statut', 'Validé par', 'Date']
    for i, hd in enumerate(cols):
        cell = ws.cell(4, i + 1, hd)
        cell.font, cell.fill = font(WHITE, bold=True), F_SECTION
    for k, (chap, suj, choix, orig, pq, pil, st) in enumerate(entries):
        vals = [k + 1, chap, suj, choix, orig, pq, pil, st, VALIDE_PAR if st == 'Validé' else '', date if st == 'Validé' else '']
        for i, v in enumerate(vals):
            cell = ws.cell(5 + k, i + 1, v)
            cell.font = font(bold=(i == 7 and st != 'Validé'))
            cell.alignment = Alignment(wrap_text=True, vertical='top')
    rj = 6 + len(entries)
    ws.cell(rj, 3, 'Choix « À valider »').font = font(bold=True)
    ws.cell(rj, 4, f'=COUNTIF(H5:H{rj - 2},"À valider")').font = font(bold=True)
    for k, w in {'A': 5, 'B': 12, 'C': 22, 'D': 60, 'E': 16, 'F': 48, 'G': 24, 'H': 11, 'I': 10, 'J': 11}.items():
        ws.column_dimensions[k].width = w
    ws.freeze_panes = 'A5'
    return ws


def readme_sheet(wb, lines):
    """lines : (texte, style) avec style dans title, section, grey ou None."""
    ws = wb.create_sheet('Lisez-moi')
    ws.sheet_view.showGridLines = False
    for i, (txt, st) in enumerate(lines):
        cell = ws.cell(i + 1, 1, txt)
        if st == 'title':
            cell.font = font(bold=True, size=16)
        elif st == 'section':
            cell.font, cell.fill = font(WHITE, bold=True), F_SECTION
        else:
            cell.font = font(GREY, italic=True) if st == 'grey' else font()
    ws.column_dimensions['A'].width = 160
    return ws


ORDER = ['Lisez-moi', 'Journal des choix', 'Check', 'KPIS', 'P&L', 'Cash flow', 'CA', 'RH', 'Charges', 'Financement',
         'Hypothèses']


def finalize(wb, path, extra_order=()):
    """Range les onglets dans l'ordre de la méthode (les onglets absents sont ignorés) et enregistre."""
    names = [n for n in ORDER if n in wb.sheetnames] + [n for n in extra_order if n in wb.sheetnames]
    names += [n for n in wb.sheetnames if n not in names]
    wb._sheets = [wb[n] for n in names]
    wb.active = 0
    wb.save(path)
    if NO_NOTE:
        print(f'{len(NO_NOTE)} ligne(s) sans commentaire :', '; '.join(list(NO_NOTE.values())[:20]))
