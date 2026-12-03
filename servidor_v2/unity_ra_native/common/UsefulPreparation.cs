using System;
namespace UnityRA.Native
{
    // One optional window, driven by validated pending work, not every launch.
    public sealed class UsefulPreparation
    {
        double started=-1;
        bool complete;
        public int Remaining(double elapsed){return started<0?25:Math.Max(0,(int)Math.Ceiling(25-(elapsed-started)));}
        public bool Visible(HudView view)
        {
            if(complete||view==null)return false;
            var w=view.Worker;
            if(w==null||!w.Connected||w.AgeSeconds<0||w.AgeSeconds>5)return false;
            if(w.State=="failed"||w.State=="stopped"||w.InitialPending<=0){complete=true;return false;}
            if(started<0)started=view.Elapsed;
            if(Remaining(view.Elapsed)==0){complete=true;return false;}
            return true;
        }
    }
}
