using System.Threading.Tasks;

namespace CleanRoom.Tests
{
    public sealed class RuntimeConfigTests
    {
        public string SyncHelperAllowedInTests(Task<string> t)
        {
            return t.GetAwaiter().GetResult();
        }
    }
}
