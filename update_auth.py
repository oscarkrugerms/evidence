"""Detached Ed25519 manifest signatures. Trust must be provisioned independently."""
import argparse, os
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey,Ed25519PrivateKey

# Maintainer may pin an independently established public key here in a reviewed release.
OFFICIAL_PUBLIC_KEY = None

def key_path():
    if os.name=="nt":
        return Path(os.environ["LOCALAPPDATA"])/"PDFTools"/"Evidence-update-trust"/"public.pem"
    from linux_support import state_dir
    return state_dir()/"update-public.pem"

def trusted_key():
    if OFFICIAL_PUBLIC_KEY:
        return Ed25519PublicKey.from_public_bytes(bytes.fromhex(OFFICIAL_PUBLIC_KEY))
    p=key_path()
    if not p.is_file() or p.is_symlink():return None
    key=serialization.load_pem_public_key(p.read_bytes())
    if not isinstance(key,Ed25519PublicKey):raise ValueError("Chave de atualização não é Ed25519")
    return key

def payload(manifest):
    return b"Evidence update manifest v1\x00"+manifest

def verify(manifest,signature,key=None):
    key=key or trusted_key()
    if key is None:raise ValueError("Chave de atualização independente não configurada")
    if len(signature)!=64:raise ValueError("Assinatura Ed25519 inválida")
    try:key.verify(signature,payload(manifest))
    except Exception as exc:raise ValueError("Assinatura do manifesto inválida") from exc

def main():
    p=argparse.ArgumentParser();p.add_argument("action",choices=["sign","verify"]);p.add_argument("manifest",type=Path);p.add_argument("signature",type=Path);p.add_argument("key",type=Path);a=p.parse_args()
    raw=a.manifest.read_bytes()
    if a.action=="sign":
        import getpass
        key=serialization.load_pem_private_key(a.key.read_bytes(),password=getpass.getpass("Senha da chave Ed25519: ").encode())
        if not isinstance(key,Ed25519PrivateKey):raise ValueError("Chave não é Ed25519")
        with a.signature.open("xb") as f:f.write(key.sign(payload(raw)))
    else:
        key=serialization.load_pem_public_key(a.key.read_bytes())
        verify(raw,a.signature.read_bytes(),key)
        print("Manifesto conferido.")
if __name__=="__main__":main()
