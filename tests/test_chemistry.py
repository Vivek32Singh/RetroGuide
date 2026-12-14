from uuid import UUID
import pytest
from retroguide.chemistry.identity import identify, molecule_id, source_key, InvalidMolecule
from retroguide.chemistry.fingerprints import generate, query_ecfp4, validate_packed, verify_compatible, FingerprintError

KEY = '0484b0ae-0a7a-8c49-bdc8-c6f845ff9034'


def test_upstream_readme_example():
    smi = 'CNCC(C)NC(=O)C1(C(C)(C)OC)CC1'
    _, mol = identify(smi)
    fp = generate(mol)
    assert fp['ecfp4'].hex().startswith('40000000000000000000800000002400')
    assert fp['fcfp4'].hex().startswith('e0001400000000000000000000000000')
    assert fp['maccs'].hex() == '00000200000002002021227c488b9c02100615ffcc'
    assert query_ecfp4(smi) == fp['ecfp4']
    verify_compatible(validate_packed(fp), mol)


def test_canonical_equivalence():
    a, _ = identify('CCO')
    b, _ = identify('OCC')
    assert a.structure_id == b.structure_id
    assert a.original_smiles != b.original_smiles
    assert molecule_id(a, KEY) == molecule_id(b, KEY)


@pytest.mark.parametrize('a,b', [('F[C@H](Cl)Br', 'F[C@@H](Cl)Br'), ('CCO','[13CH3]CO'),
    ('CC(=O)O','CC(=O)[O-]'), ('CC(=O)[O-].[Na+]','CC(=O)[O-]'), ('CC(=O)C','C=C(O)C'),
    ('F/C=C/F','F/C=C\\F')])
def test_distinct_chemical_identities(a,b):
    ia, _ = identify(a)
    ib, _ = identify(b)
    assert ia.structure_id != ib.structure_id
    assert molecule_id(ia, KEY) != molecule_id(ib, KEY)


def test_distinct_upstream_keys_are_not_merged():
    a, _ = identify('CCO')
    assert molecule_id(a, KEY) != molecule_id(a, '1484b0ae-0a7a-8c49-bdc8-c6f845ff9034')


@pytest.mark.parametrize('smi', ['', 'not smiles', None, 'C1CC'])
def test_invalid_smiles(smi):
    with pytest.raises(InvalidMolecule):
        identify(smi)


def test_source_key_types():
    u = UUID(KEY)
    assert source_key(u.bytes) == source_key(u) == source_key(KEY) == KEY
    with pytest.raises(ValueError):
        source_key('123')


def test_malformed_fingerprint():
    _, mol = identify('CCO')
    fp = generate(mol)
    with pytest.raises(FingerprintError):
        validate_packed(fp | {'ecfp4': bytes(255)})
    with pytest.raises(FingerprintError):
        validate_packed(fp | {'maccs': bytes([128]) + bytes(20)})


def test_bit_order_mismatch_detected():
    _, mol = identify('CCO')
    fp = generate(mol)
    wrong = fp | {'ecfp4': fp['ecfp4'][::-1]}
    with pytest.raises(FingerprintError, match='byte mismatch'):
        verify_compatible(wrong, mol)
