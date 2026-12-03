namespace UnityRA.Native
{
    // Two retries per game session, after confirmed process exit.
    // This never authorizes another launch while the old worker is alive.
    public sealed class RecoveryBudget
    {
        int attempts;
        public int NextDelay(bool exited)
        {
            if(!exited||attempts>=2)return 0;
            attempts++;
            return attempts*1000;
        }
    }
}
