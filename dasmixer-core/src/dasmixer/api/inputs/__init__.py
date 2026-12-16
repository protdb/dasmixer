"""Input parsers package with automatic registration."""

from ...utils import logger
from .base import BaseImporter
from .registry import registry

# Import base classes for external use
try:
    from .spectra.base import SpectralDataParser
except ImportError:
    SpectralDataParser = None

try:
    from .peptides.base import IdentificationParser
except ImportError:
    IdentificationParser = None


def register_parsers():
    """
    Register all available parsers.
    
    This function is called automatically on module import.
    Parsers that fail to import are silently skipped.
    
    Future plugin system will scan additional directories
    and call register() function from plugin modules.
    """
    # Spectra parsers
    try:
        from .spectra.mgf import MGFParser
        registry.add_spectra_parser("MGF", MGFParser)
    except ImportError as e:
        logger.exception(e)
    try:
        from .spectra.plgs_mgf_with_leid import MGFParserPLGS
        registry.add_spectra_parser("MGF (PLGS Pseudo-DIA)", MGFParserPLGS)
    except ImportError as e:
        logger.exception(e)
    # Additional spectra parsers can be added here
    # try:
    #     from .spectra.mzml import MZMLParser
    #     registry.add_spectra_parser("MZML", MZMLParser)
    # except ImportError:
    #     pass
    
    # Identification parsers
    try:
        from .peptides.PowerNovo2 import PowerNovo2Importer
        registry.add_identification_parser("PowerNovo2", PowerNovo2Importer)
    except ImportError as e:
        logger.exception(e)
    
    try:
        from .peptides.MQ_Evidences import MaxQuantEvidenceParser
        registry.add_identification_parser("MaxQuant", MaxQuantEvidenceParser)
    except ImportError as e:
        logger.exception(e)

    try:
        from .peptides.PLGS import PLGSImporter
        registry.add_identification_parser("PLGS", PLGSImporter)
    except ImportError as e:
        logger.exception(e)

    try:
        from .peptides.PeptideShaker import PeptideShakerImporter
        registry.add_identification_parser("PeptideShaker XLS", PeptideShakerImporter)
    except ImportError as e:
        logger.exception(e)

    try:
        from .peptides.MzTab import MzTabImporter
        registry.add_identification_parser("mzTab", MzTabImporter)
    except ImportError as e:
        logger.exception(e)

    try:
        from .peptides.CasaNovo import CasaNovoImporter
        registry.add_identification_parser("CasaNovo", CasaNovoImporter)
    except ImportError as e:
        logger.exception(e)

    try:
        from .peptides.PiPrimeNovo import PiPrimeNovoImporter
        registry.add_identification_parser("Pi-PrimeNovo", PiPrimeNovoImporter)
    except ImportError as e:
        logger.exception(e)

    try:
        from .peptides.novor import NovorImporter
        registry.add_identification_parser("Novor", NovorImporter)
    except ImportError as e:
        logger.exception(e)

    try:
        from .peptides.amanda import AmandaImporter
        registry.add_identification_parser("Amanda", AmandaImporter)
    except ImportError as e:
        logger.exception(e)


# Auto-register on import
register_parsers()

__all__ = [
    'BaseImporter',
    'IdentificationParser',
    'SpectralDataParser',
    'registry'
]
