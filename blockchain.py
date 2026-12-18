"""OTS proof verification against two public Bitcoin mainnet sources.
Checks the proof path, header SHA256d, PoW and chain-depth observations.
Does not claim a full node's independent consensus validation.
"""
import hashlib, json, re, struct, subprocess, sys, os
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from core import hashfile, now
SOURCES=("https://blockstream.info/api","https://mempool.space/api")
DEPTH=6
def sha2(data):return hashlib.sha256(hashlib.sha256(data).digest()).digest()
def parse_proof(path):
    from ots_windows import setup_windows
    setup_windows()
    from opentimestamps.core.timestamp import DetachedTimestampFile
    from opentimestamps.core.serialize import StreamDeserializationContext
    from opentimestamps.core.op import OpSHA256
    from opentimestamps.core.notary import BitcoinBlockHeaderAttestation
    if Path(path).stat().st_size>2*1024*1024:raise ValueError("Comprovante excede limite")
    with open(path,"rb") as f:proof=DetachedTimestampFile.deserialize(StreamDeserializationContext(f))
    if proof.file_hash_op!=OpSHA256():raise ValueError("Algoritmo do comprovante não é SHA-256")
    paths=[{"altura":att.height,"raiz":msg.hex()} for msg,att in proof.timestamp.all_attestations() if type(att) is BitcoinBlockHeaderAttestation]
    return {"sha256":proof.file_digest.hex(),"caminhos":paths}
def parsed(path):
    p=subprocess.run([sys.executable,__file__,"--parse",str(path)],capture_output=True,text=True,encoding="utf-8",env={**os.environ,"PYTHONIOENCODING":"utf-8"},timeout=20,creationflags=0x08000000 if os.name=="nt" else 0)
    if p.returncode:raise ValueError(p.stderr[-1000:] or "Comprovante inválido")
    return json.loads(p.stdout)
def get(base,route):
    req=Request(base+route,headers={"User-Agent":"PDFTools-Evidence/2.2.1","Accept":"text/plain"})
    with urlopen(req,timeout=8) as r:
        if not r.geturl().startswith(base+"/"):raise ValueError("Redirecionamento inesperado")
        data=r.read(4097)
        if len(data)>4096:raise ValueError("Resposta excessiva")
        return data.decode("ascii").strip()
def inspect_header(raw,bhash,merkle):
    if not re.fullmatch(r"[0-9a-fA-F]{160}",raw) or not re.fullmatch(r"[0-9a-f]{64}",bhash):raise ValueError("Cabeçalho inválido")
    h=bytes.fromhex(raw)
    if sha2(h)[::-1].hex()!=bhash:raise ValueError("Hash do cabeçalho divergente")
    if h[36:68].hex()!=merkle:raise ValueError("Raiz Merkle divergente da prova")
    bits=struct.unpack_from("<I",h,72)[0];exp=bits>>24;mant=bits&0x007fffff
    if not 3<=exp<=32 or not mant or bits&0x00800000:raise ValueError("Alvo PoW inválido")
    target=mant<<(8*(exp-3))
    if target>0xffff<<(8*(0x1d-3)) or int.from_bytes(sha2(h),"little")>target:raise ValueError("PoW inválida")
    return datetime.fromtimestamp(struct.unpack_from("<I",h,68)[0],timezone.utc).isoformat()
def lookup(base,altura,raiz,fetch):
    h=fetch(base,f"/block-height/{altura}").lower()
    if not re.fullmatch(r"[0-9a-f]{64}",h):raise ValueError("Hash inválido")
    raw=fetch(base,f"/block/{h}/header").lower()
    date=inspect_header(raw,h,raiz)
    tip=int(fetch(base,"/blocks/tip/height"))
    if tip<altura:raise ValueError("Altura da ponta incompatível")
    if fetch(base,f"/block-height/{altura}").lower()!=h:raise ValueError("Bloco alterado durante consulta")
    return {"fonte":base,"bloco":h,"cabecalho":raw,"horario_bloco_utc":date,"confirmacoes":tip-altura+1,"altura_ponta":tip}
def verify_proof(data,proof,fetch=get,parser=parsed,cache=None):
    result={"sha256":hashfile(data),"consultado":now(),"estado":"sem_comprovante"}
    if not Path(proof).is_file():return result
    result["sha256_ots"]=hashfile(proof)
    try:
        p=parser(proof)
        if p["sha256"]!=result["sha256"]:raise ValueError("Comprovante pertence a outro arquivo")
    except Exception as e:return {**result,"estado":"prova_invalida_ou_indisponivel","detalhe":str(e)}
    result["tentativas"]=[]
    if not p["caminhos"]:return {**result,"estado":"aguardando_bloco"}
    cache={} if cache is None else cache
    for path in sorted(p["caminhos"],key=lambda x:x["altura"])[:8]:
        height,root=path["altura"],path["raiz"];sources=[]
        if not isinstance(height,int) or not 0<=height<=10000000 or not re.fullmatch("[0-9a-f]{64}",root):continue
        for base in SOURCES:
            key=(base,height,root)
            if key not in cache:
                try:cache[key]=lookup(base,height,root,fetch)
                except Exception as e:cache[key]={"fonte":base,"erro":str(e)}
            sources.append(cache[key])
        result["tentativas"].append({"altura":height,"raiz_merkle":root,"fontes":sources})
        if all("bloco" in s for s in sources) and sources[0]["bloco"]==sources[1]["bloco"] and sources[0]["cabecalho"]==sources[1]["cabecalho"]:
            depth=min(s["confirmacoes"] for s in sources)
            result.update(altura=height,bloco=sources[0]["bloco"],horario_bloco_utc=sources[0]["horario_bloco_utc"],confirmacoes=depth,estado="verificado_duas_fontes" if depth>=DEPTH else "aguardando_profundidade")
            if depth>=DEPTH:return result
    if "altura" not in result:result["estado"]="fontes_nao_concordantes_ou_indisponiveis"
    return result
if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--parse":
        print(json.dumps(parse_proof(sys.argv[2])))
