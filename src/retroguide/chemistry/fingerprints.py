"""USearchMolecules-compatible packed fingerprints; see docs/upstream.md."""
import numpy as np
from rdkit.Chem import rdFingerprintGenerator, rdMolDescriptors
from .identity import parse_smiles

WIDTHS = {"ecfp4": 256, "fcfp4": 256, "maccs": 21}
FINGERPRINT_VERSION = "morgan-r2-2048-no-chirality-msb-v1"
_ECFP = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048, includeChirality=False)
_FCFP = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048, includeChirality=False,
    atomInvariantsGenerator=rdFingerprintGenerator.GetMorganFeatureAtomInvGen())


class FingerprintError(ValueError):
    pass


def pack(bits) -> bytes:
    return np.packbits(np.asarray(bits, dtype=np.uint8), bitorder="big").tobytes()


def generate(mol) -> dict[str, bytes]:
    return {"ecfp4": pack(_ECFP.GetFingerprintAsNumPy(mol)),
            "fcfp4": pack(_FCFP.GetFingerprintAsNumPy(mol)),
            "maccs": pack(rdMolDescriptors.GetMACCSKeysFingerprint(mol))}


def query_ecfp4(smiles: str) -> bytes:
    return pack(_ECFP.GetFingerprintAsNumPy(parse_smiles(smiles)))


def validate_packed(row: dict) -> dict[str, bytes]:
    out = {}
    for name, width in WIDTHS.items():
        value = row.get(name)
        if not isinstance(value, (bytes, bytearray, memoryview)) or len(value) != width:
            raise FingerprintError(f"{name}: expected {width} packed bytes")
        out[name] = bytes(value)
    if not any(out["ecfp4"]) or not any(out["fcfp4"]):
        raise FingerprintError("all-zero Morgan fingerprint")
    # MACCS has 167 RDKit positions, with position zero unused and one padding bit.
    if out["maccs"][0] & 0x80 or out["maccs"][-1] & 1:
        raise FingerprintError("MACCS unused or padding bit is nonzero")
    return out


def verify_compatible(published: dict[str, bytes], mol) -> None:
    generated = generate(mol)
    for name in WIDTHS:
        if published[name] != generated[name]:
            raise FingerprintError(f"{name}: upstream/local byte mismatch; check RDKit version, schema and bit order")
