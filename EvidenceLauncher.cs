// Native Windows entry point. No Python environment search outside installation.
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Windows.Forms;

internal static class EvidenceLauncher {
    [STAThread]
    private static int Main(string[] args) {
        bool smoke = Array.IndexOf(args, "--smoke") >= 0;
        bool verifier = Array.IndexOf(args, "--verificador") >= 0;
        bool english = Array.IndexOf(args, "--english") >= 0;
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string log = Path.Combine(root, "Evidence-inicializacao.log");
        var tail = new StringBuilder();
        object guard = new object();
        Action<string> append = delegate(string line) {
            if (line == null) return;
            lock (guard) {
                tail.AppendLine(line);
                if (tail.Length > 65536) tail.Remove(0, tail.Length - 65536);
            }
        };
        try {
            foreach (string arg in args) if (arg != "--smoke" && arg != "--verificador" && arg != "--english") throw new ArgumentException("Argumentos não reconhecidos.");
            string py = Path.Combine(root, "runtime", "python.exe");
            if (!File.Exists(py)) py = Path.Combine(root, ".venv", "Scripts", "python.exe");
            string script = Path.Combine(root, "evidence_gui.py");
            if (!File.Exists(py) || !File.Exists(script))
                throw new FileNotFoundException("Instalação incompleta. Reinstale o Evidence pelo instalador oficial.");
            var psi = new ProcessStartInfo(py, "-u \"" + script + "\"" + (smoke ? " --smoke" : "") + (verifier ? " --verificador" : "") + (english ? " --lang en" : ""));
            psi.WorkingDirectory = root;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            psi.StandardOutputEncoding = Encoding.UTF8;
            psi.StandardErrorEncoding = Encoding.UTF8;
            psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            psi.EnvironmentVariables["EVIDENCE_LAUNCHER_PID"] = Process.GetCurrentProcess().Id.ToString();
            foreach (string key in new string[] { "PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV" })
                psi.EnvironmentVariables.Remove(key);
            using (var child = new Process()) {
                child.StartInfo = psi;
                child.OutputDataReceived += delegate(object o, DataReceivedEventArgs e) { append(e.Data); };
                child.ErrorDataReceived += delegate(object o, DataReceivedEventArgs e) { append(e.Data); };
                if (!child.Start()) throw new InvalidOperationException("Não foi possível iniciar o Evidence.");
                child.BeginOutputReadLine();
                child.BeginErrorReadLine();
                child.WaitForExit();
                if (child.ExitCode != 0) throw new InvalidOperationException("Evidence encerrou com código " + child.ExitCode + ".");
            }
            return 0;
        } catch (Exception e) {
            string details = e.Message;
            try {
                File.WriteAllText(log, DateTimeOffset.Now.ToString("o") + Environment.NewLine + details + Environment.NewLine + tail.ToString(), new UTF8Encoding(false));
                details += "\n\nDiagnóstico: " + log;
            } catch { details += "\nNão foi possível gravar o diagnóstico."; }
            if (!smoke) MessageBox.Show(details, "Evidence — inicialização", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
