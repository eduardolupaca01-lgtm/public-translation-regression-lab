using System;
namespace UnityRA.Native
{
    public sealed class WorkerView
    {
        public string State="validando";
        public bool Connected;
        public int Prepared,CacheHits,Rejected,Pending,InitialTotal,InitialPending;
        public double AgeSeconds;
        public WorkerView Copy(){return (WorkerView)MemberwiseClone();}
    }
    public sealed class HudView
    {
        public WorkerView Worker=new WorkerView();
        public int Observed,Applied,Excluded,FontRejected,Errors,Scanned,CaptureErrors;
        public double Elapsed;
        public bool StartupReleased;
        public string Locale="auto";
        public int SecondsRemaining {get{return Math.Max(0,(int)Math.Ceiling(25-Elapsed));}}
        public string Summary()
        {
            var w=Worker??new WorkerView();
            string state=w.Connected?"Conectada":w.State;
            return "IA Traductora - Unity RA08 | F10\n"+state+
                " | Listos: "+(w.Prepared+w.CacheHits)+" | Pendientes: "+w.Pending+
                "\nMemoria: "+w.CacheHits+" | Rechazados: "+w.Rejected+
                "\nCapturados: "+Observed+" | Aplicaciones: "+Applied+
                "\nExcluidos: "+Excluded+" | Fuentes: "+FontRejected+" | Errores: "+Errors+
                "\nComponentes vistos: "+Scanned+" | Fallos de captura: "+CaptureErrors+
                "\nIdioma: "+Locale+" | F10: cerrar diagnostico";
        }
    }
}
