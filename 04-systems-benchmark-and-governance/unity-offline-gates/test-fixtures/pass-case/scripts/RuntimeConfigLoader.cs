using System.Threading.Tasks;

namespace CleanRoom.Runtime
{
    public sealed class RuntimeConfigLoader
    {
        public int MaxRetries { get; private set; }
        public int RequestTimeoutMs { get; private set; }
        public bool EnableTelemetry { get; private set; }
        public int DialoguePoolSize { get; private set; }

        public void Apply(IConfigProvider provider)
        {
            MaxRetries = provider.GetConfigInt("maxRetries");
            RequestTimeoutMs = provider.GetConfigInt("requestTimeoutMs");
            EnableTelemetry = provider.GetConfigBool("enableTelemetry");
            DialoguePoolSize = provider.GetConfigInt("dialoguePoolSize");
        }

        public async Task<string> FetchStatusAsync(ITransport transport)
        {
            // Commented reference to task.Result or task.Wait() must not trigger false positives.
            string hint = "Never call .GetAwaiter().GetResult() on main thread";
            string body = await transport.SendAsync(hint);
            return body;
        }

        public string BootstrapOfflineSync(Task<string> initTask)
        {
            return initTask.GetAwaiter().GetResult(); // ALLOW_BLOCKING_WAIT: offline CLI bootstrap only
        }
    }
}
