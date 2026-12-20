import io, os, tempfile, unittest, zipfile, json, socket
from pathlib import Path
from unittest.mock import patch
from core import Session, safe, unique_paths, verify, export_zip, manifest, digest
from reports import publish
import organized, audit, updates, update_auth, web_proxy

class Paths(unittest.TestCase):
    def test_windows_ambiguous(self):
        for names in (["A.txt","a.txt"],["A/x","a/y"],["dir","dir/x"],["dir/x","dir"]):
            with self.subTest(names=names),self.assertRaises(ValueError):unique_paths(names)
        for name in ("CON.txt","foo/COM1","NUL","bad?.txt","LPT¹.txt","x."):
            with self.subTest(name=name),self.assertRaises(ValueError):safe(name)
        self.assertEqual(unique_paths(["A/x","A/y"]),["A/x","A/y"])
    def test_supplemental_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);r=p/"root";r.mkdir();(r/"original").write_bytes(b"abc");manifest(r)
            z=export_zip(r,p/"out.zip",certification={"proof.tsr":b"proof"})
            self.assertIn("OK",verify(z))
            with zipfile.ZipFile(z) as src,zipfile.ZipFile(p/"bad.zip","w") as out:
                for n in src.namelist():out.writestr(n,b"changed" if n=="Certificacao/proof.tsr" else src.read(n))
            with self.assertRaises(ValueError):verify(p/"bad.zip")
    def test_ambiguous_zip(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"test.zip"
            with zipfile.ZipFile(p,"w") as z:
                for n in ("A.txt","a.txt"):z.writestr(n,b"x")
                z.writestr("SHA256SUMS.txt","".join(digest(b"x")+"  "+n+"\n" for n in ("A.txt","a.txt")))
            with self.assertRaises(ValueError):verify(p)

class Presentation(unittest.TestCase):
    def test_no_copy_or_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            s=Session.create(td,"video","Test","Test","",[0,0,100,100],organized=True)
            try:
                v=s.root/"Video/Gravacao-consolidada.mp4";v.write_bytes(b"synthetic")
                s.register(v.relative_to(s.root).as_posix(),"video_derivado",duracao_s=1)
                s.event("encerramento");publish(s)
                out=organized.outer(s.root)
                foreign=out/"Gravacao.mp4";foreign.write_bytes(b"foreign")
                organized.present(s.root)
                self.assertEqual(foreign.read_bytes(),b"foreign")
                self.assertFalse((out/"Gravacao (2).mp4").exists())
                # Existing divergent files must not be erased or called valid.
                with self.assertRaises(ValueError):organized.verify_presentation(out)
                foreign.unlink()
                self.assertIn("OK",organized.verify_presentation(out))
            finally:s.close()
    def test_recovered_video_narrative_pdf_and_html(self):
        import editorial
        from pypdf import PdfReader
        with tempfile.TemporaryDirectory() as td:
            for recovered in (True,False):
                with self.subTest(recovered=recovered):
                    s=Session.create(td,"video","Test","Test","",[0,0,100,100],organized=True)
                    try:
                        name="Video/Gravacao-consolidada.mp4"
                        video=s.root/name;video.write_bytes(b"synthetic")
                        s.register(name,"artefato_recuperado" if recovered else "video_derivado",duracao_s=1)
                        s.event("encerramento");publish(s)
                        result=editorial.summary(s.events,{},{"subject":"CN=Teste"},[],[],"imediato")
                        result["package"]={"arquivo":"Evidencias.zip","sha256":digest(b"zip"),"bytes":3}
                        result["video"]={"arquivo":name+" (no ZIP)","sha256":digest(b"synthetic"),"bytes":9,"duracao_s":None if recovered else 1}
                        pdf=Path(td)/("out-"+str(recovered)+".pdf")
                        html=pdf.with_suffix(".html")
                        publish(s,pdf_only=pdf,final_fields=[("Teste","OK")],emission_mode="imediato",executive=result,html_path=html)
                        for body in (" ".join(" ".join(p.extract_text() for p in PdfReader(pdf).pages).split())," ".join(html.read_text(encoding="utf-8").split())):
                            self.assertIn(name,body)
                            self.assertIn("interior do pacote eletrônico Evidencias.zip",body)
                            self.assertNotIn("arquivo eletrônico Gravacao.mp4",body)
                            if recovered:
                                self.assertIn("O arquivo foi recuperado",body)
                                self.assertIn("não foram confirmadas",body)
                                self.assertNotIn("A derivação do vídeo a partir dos segmentos originais está registrada",body)
                            else:
                                self.assertIn("A derivação do vídeo a partir dos segmentos originais está registrada",body)
                    finally:s.close()
    def test_mp4_in_zip_and_pdf_export(self):
        from pypdf import PdfWriter,PdfReader
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);pdf=p/"test.pdf";w=PdfWriter();w.add_blank_page(100,100)
            w.add_attachment("SHA256SUMS.txt",(digest(b"video")+"  Video/Gravacao-consolidada.mp4\n").encode());w.add_attachment("Eventos.jsonl",b"");w.write(pdf)
            with patch("finalizacao.verify_embedded",return_value={"arquivos_originais":"conferidos"}):
                r=audit.verify_all(pdf,archive=p/"zip")
                self.assertIn("interno ao ZIP conferido",r["mp4"])
            dest=audit.export_verification_pdf(r,p);self.assertGreater(len(PdfReader(dest).pages),0)
            self.assertIn("MP4",PdfReader(dest).pages[0].extract_text())

class Trust(unittest.TestCase):
    def test_signed_manifest(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key=Ed25519PrivateKey.generate();raw=b"sha  package\n";sig=key.sign(update_auth.payload(raw))
        update_auth.verify(raw,sig,key.public_key())
        for a,b in ((raw+b"x",sig),(raw,b"x"*64)):
            with self.assertRaises(ValueError):update_auth.verify(a,b,key.public_key())
        with patch("update_auth.trusted_key",return_value=None):
            with self.assertRaises(ValueError):update_auth.verify(raw,sig)
    def test_signed_download_fail_closed(self):
        from test_evidence_v250 import release,fetch
        r=updates.select_release([release()])
        with tempfile.TemporaryDirectory() as td,patch("update_auth.trusted_key",return_value=None):
            self.assertFalse(updates.authenticated_downloadable(r))
            with self.assertRaises(ValueError):updates.download(r,td,fetch,require_signature=True)
            self.assertEqual(list(Path(td).iterdir()),[])
    def test_signed_download(self):
        from test_evidence_v250 import release,MANIFEST,DATA,Response,asset
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key=Ed25519PrivateKey.generate();sig=key.sign(update_auth.payload(MANIFEST))
        row=release();row["assets"].append(asset("SHA256SUMS.txt.sig",sig))
        r=updates.select_release([row])
        def fetch(req,timeout):
            data=sig if req.full_url.endswith(".sig") else MANIFEST if req.full_url.endswith(".txt") else DATA
            return Response(data,req.full_url)
        with tempfile.TemporaryDirectory() as td,patch("update_auth.trusted_key",return_value=key.public_key()):
            self.assertTrue(updates.authenticated_downloadable(r))
            f,h=updates.download(r,td,fetch,require_signature=True);self.assertEqual(f.read_bytes(),DATA)

class Network(unittest.TestCase):
    def test_resolve_each_tunnel(self):
        public=[(socket.AF_INET,socket.SOCK_STREAM,0,"",("8.8.8.8",443))]
        private=[(socket.AF_INET,socket.SOCK_STREAM,0,"",("127.0.0.1",443))]
        with patch("socket.getaddrinfo",side_effect=[public,private]):
            self.assertEqual(web_proxy.endpoint("example.org:443"),["8.8.8.8"])
            with self.assertRaises(ValueError):web_proxy.endpoint("example.org:443")
        for authority in ("127.0.0.1:443","example.org:444","user@example.org:443","example.org:443/path"):
            with self.assertRaises(ValueError):web_proxy.endpoint(authority)
    def test_proxy_blocks_private(self):
        with web_proxy.pinned_proxy() as url:
            with socket.create_connection(("127.0.0.1",int(url.rsplit(":",1)[1])),timeout=2) as c:
                c.sendall(b"CONNECT 127.0.0.1:443 HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
                self.assertIn(b"403",c.recv(4096))

@unittest.skipUnless(os.name!="nt","Linux")
class Installer(unittest.TestCase):
    def test_shortcut_ownership(self):
        import install_linux as i
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"Evidence.desktop";launcher=Path(td)/"evidence"
            p.write_text("unrelated")
            with self.assertRaises(FileExistsError):i.desktop_entry(p,launcher)
            self.assertEqual(p.read_text(),"unrelated")
            p.write_bytes(i.desktop_bytes(launcher,legacy=True))
            i.desktop_entry(p,launcher);self.assertTrue(i.owned(p,(i.desktop_bytes(launcher),)))
            self.assertIn(b"X-Evidence-Managed=true",p.read_bytes())
    def test_uninstall_preserves_unrelated(self):
        import install_linux as i
        with tempfile.TemporaryDirectory() as td:
            base=Path(td)/"evidence";state=base/"state";state.mkdir(parents=True)
            desktop=Path(td)/"Desktop";desktop.mkdir();foreign=desktop/"Evidence.desktop";foreign.write_text("foreign")
            apps=Path(td)/"applications";apps.mkdir();own=apps/"evidence.desktop";i.desktop_entry(own,base/"evidence")
            with patch.object(i,"state_dir",return_value=state),patch("sys.argv",["install_linux.py","--uninstall"]),patch("os.geteuid",return_value=1000),patch("subprocess.check_output",return_value=str(desktop)),patch.dict(os.environ,{"XDG_DATA_HOME":td}):
                self.assertEqual(i.main(),0)
            self.assertFalse(own.exists());self.assertEqual(foreign.read_text(),"foreign")

if __name__=="__main__":unittest.main()
