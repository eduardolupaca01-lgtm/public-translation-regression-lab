using System;
namespace UnityRA.Native
{
    // Bounded presentation polling, not a change to Unity time or animation.
    // Setter notifications remain queued between passes.
    public sealed class CaptureCadence
    {
        double next,last;
        bool started;
        public int Passes {get;private set;}
        public int MaxMicroseconds {get;private set;}
        public bool Begin(double now)
        {
            if(double.IsNaN(now)||double.IsInfinity(now)||now<0)return false;
            if(started&&now<last)return false;
            last=now;
            if(started&&now+0.0000001<next)return false;
            started=true;next=now+0.05;
            if(Passes<int.MaxValue)Passes++;
            return true;
        }
        public void Record(double milliseconds)
        {
            if(double.IsNaN(milliseconds)||milliseconds<0)return;
            int value=(int)Math.Min(int.MaxValue,Math.Ceiling(milliseconds*1000));
            if(value>MaxMicroseconds)MaxMicroseconds=value;
        }
    }
}
