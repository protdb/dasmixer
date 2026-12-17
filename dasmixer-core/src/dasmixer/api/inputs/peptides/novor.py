import pandas as pd
from pyteomics.proforma import parse

from .table_importer import ColumnRenames, SimpleTableImporter


renames = ColumnRenames(
    seq_no='seq_no',
    sequence='sequence',
    ppm='ppm',
    score='score',
    positional_scores='positional_scores',
    canonical_sequence='canonical_sequence',
)

class NovorImporter(SimpleTableImporter):
    separator = ', '
    csv_reader_kwargs = {
        'header': None,
        'names': ['seq_no', 'scanNum', 'RT', 'mz(data)', 'z', 'pepMass(denovo)', 'err(data-denovo)', 'ppm', 'score',
                 'sequence', 'positional_scores'],
        'engine': 'python',
        'comment': '#'
    }
    spectra_id_field = 'seq_no'
    renames = renames

    ptm_replacements: list[tuple[str, str]] | None = None

    def _get_ptm_replacements(self):
        renames = {
            'Carbamidomethylation': 'Carbamidomethyl',
        }
        fixed = []
        with open(self.file_path) as f:
            for line in f:
                if line.startswith('# fixedModifications') or line.startswith('# variableModifications'):
                    fixed = [x.split(' of ')[0] for x in line.split(' = ')[1].split(', ')]
                    break
        self.ptm_replacements = []
        for idx, name in enumerate(fixed):
            self.ptm_replacements.append((f'({idx})', f'[{renames.get(name, name)}]'))

    @staticmethod
    def _process_pos_score(score):
        if isinstance(score, str):
            return [float(x)/100 for x in score.split('-')]
        return None

    def process_sequence(self, sequence) -> str:
        if self.ptm_replacements is None:
            return sequence
        for substr, repl in self.ptm_replacements:
            sequence = sequence.replace(substr, repl)
        return sequence

    def _make_proforma(self, col: pd.Series) -> pd.Series:
        if self.ptm_replacements is None:
            self._get_ptm_replacements()
        return col.apply(lambda x: self.process_sequence(x))

    @staticmethod
    def _to_canonical(proforma: str) -> str:
        print(proforma)
        return ''.join([x[0] for x in parse(proforma)[0]])


    def transform_df(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        df['sequence'] = self._make_proforma(df['sequence'])
        df['canonical_sequence'] = df['sequence'].apply(self._to_canonical)
        df['positional_scores'] = df['positional_scores'].apply(self._process_pos_score)
        df['seq_no'] = df['seq_no'] - 1
        return df
