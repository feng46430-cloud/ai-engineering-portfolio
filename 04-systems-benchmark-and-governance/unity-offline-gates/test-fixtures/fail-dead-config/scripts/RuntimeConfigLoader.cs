namespace CleanRoom.Runtime
{
    public sealed class RuntimeConfigLoader
    {
        // legacyUnusedThreshold is only mentioned in a comment and must still fail dead-config check.
        public int MaxRetries { get; private set; }
        public int RequestTimeoutMs { get; private set; }
        public int PhantomLimit { get; private set; }

        public void Apply(IConfigProvider provider)
        {
            MaxRetries = provider.GetConfigInt("maxRetries");
            RequestTimeoutMs = provider.GetConfigInt("requestTimeoutMs");
            PhantomLimit = provider.GetConfigInt("phantomMissingLimit");
        }
    }
}
