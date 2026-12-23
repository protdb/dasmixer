import re
import pandas as pd
from pyteomics.proforma import parse, to_proforma, GenericModification

from .table_importer import ColumnRenames, SimpleTableImporter

renames = ColumnRenames(
    scans='Scan Number',
    canonical_sequence='Sequence',
    score='Amanda Score',
    sequence='sequence',
)

class AmandaImporter(SimpleTableImporter):
    separator = '\t'
    spectra_id_field = 'scans'
    csv_reader_kwargs = {
        'comment': '#'
    }
    renames = renames

    mods_rg = re.compile(r"[A-Za-z](\d+)\(([^|()]+)\|[^|()]*\|(?:fixed|variable)\)")

    def get_modified_sequence(self, row) -> str:
        if not row['Modifications'] or not isinstance(row['Modifications'], str):
            return row['Sequence']
        ptms = self.mods_rg.findall(row['Modifications'])
        pf, params = parse(row['Sequence'])
        for mod in ptms:
            pos = int(mod[0]) - 1
            pf[pos] = (pf[pos][0], [GenericModification(mod[1])])

        return to_proforma(pf, **params)





    def transform_df(self, df: pd.DataFrame) -> pd.DataFrame:
        df['good_row'] = df.apply(lambda row: row['Rank'] == 1 and '_REVERSED' not in row['Protein Accessions'], axis=1)
        df = df[df['good_row']]
        df['Amanda Score'] = df['Amanda Score'].apply(lambda x: x if isinstance(x, float) else float(x.replace(',', '.')))
        df['Sequence'] = df['Sequence'].apply(lambda x: x.upper())
        df['sequence'] = df.apply(lambda row: self.get_modified_sequence(row), axis=1)
        return df

