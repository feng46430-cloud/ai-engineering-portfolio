using System.Threading.Tasks;

namespace CleanRoom.Runtime
{
    public sealed class BlockingNpcClient
    {
        public int RequestTimeoutMs { get; set; }

        public string FetchBlockingA(Task<string> req)
        {
            return req.GetAwaiter().GetResult();
        }

        public string FetchBlockingB(Task<string> req)
        {
            return req.Result;
        }

        public void FetchBlockingC(Task req)
        {
            req.Wait();
        }
    }
}
