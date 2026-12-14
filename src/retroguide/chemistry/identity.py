"""Conservative molecular identity; no parent-fragment or tautomer normalization."""
from dataclasses import dataclass
import hashlib
from uuid import UUID
from rdkit import Chem

IDENTITY_VERSION = "cxsmiles-source-key-v1"


class InvalidMolecule(ValueError):
    pass


@dataclass(frozen=True)
class Identity:
    original_smiles: str
    canonical_cxsmiles: str
    structure_id: str
    inchikey: str | None


def parse_smiles(smiles: str) -> Chem.Mol:
    if not isinstance(smiles, str) or not smiles.strip():
        raise InvalidMolecule("empty or non-string SMILES")
    params = Chem.SmilesParserParams()
    params.parseName = False
    mol = Chem.MolFromSmiles(smiles, params)
    if mol is None or mol.GetNumAtoms() == 0:
        raise InvalidMolecule("RDKit could not parse a nonempty molecule")
    return mol


def identify(smiles: str) -> tuple[Identity, Chem.Mol]:
    mol = parse_smiles(smiles)
    # Canonical CXSMILES preserves enhanced stereo and other CX chemical annotations.
    params = Chem.SmilesWriteParams()
    params.canonical = True
    params.doIsomericSmiles = True
    canonical = Chem.MolToCXSmiles(mol, params, Chem.CXSmilesFields.CX_ALL_BUT_COORDS)
    digest = hashlib.sha256((IDENTITY_VERSION + "\0" + canonical).encode()).hexdigest()
    try:
        inchikey = Chem.MolToInchiKey(mol) or None
    except (ValueError, RuntimeError):
        inchikey = None
    return Identity(smiles, canonical, digest, inchikey), mol


def source_key(value: object) -> str:
    if isinstance(value, UUID):
        key = value
    elif isinstance(value, (bytes, bytearray, memoryview)):
        key = UUID(bytes=bytes(value))
    elif isinstance(value, str):
        key = UUID(value)
    else:
        raise ValueError("missing or unsupported upstream UUID")
    if key.version != 8:
        raise ValueError("expected upstream UUIDv8")
    return str(key)


def molecule_id(identity: Identity, upstream_key: str) -> str:
    # Distinct source identifiers never merge even if canonicalization converges.
    return hashlib.sha256((identity.structure_id + "\0" + upstream_key).encode()).hexdigest()
