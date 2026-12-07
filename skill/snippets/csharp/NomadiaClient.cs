// Client C# (.NET 8+) du Scheduler API Nomadia (v1) — aucune dépendance (HttpClient + System.Text.Json).
// Environnement de TEST par défaut. Clé : variable NOMADIA_TEST_API_KEY (jamais dans le code).
// Démo : dotnet run --project . -- payload.json      ASP.NET : services.AddSingleton<NomadiaClient>().
using System;
using System.IO;
using System.Net.Http;
using System.Text;
using System.Text.Json;
using System.Threading.Tasks;

namespace Nomadia
{
    public sealed class NomadiaException : Exception
    {
        public int Status { get; }
        public string? Code { get; }
        public string? Body { get; }
        public NomadiaException(int status, string? code, string? body) : base($"Nomadia HTTP {status} {code}")
        { Status = status; Code = code; Body = body; }
    }

    public sealed class NomadiaClient
    {
        public const string TestUrl = "https://scheduler-api-test.nomadia-app.com/api";
        private static readonly HttpClient Http = new() { Timeout = TimeSpan.FromSeconds(90) };
        private readonly string _apiKey, _baseUrl;

        public NomadiaClient(string? apiKey = null, string? baseUrl = null)
        {
            _apiKey = apiKey ?? Environment.GetEnvironmentVariable("NOMADIA_TEST_API_KEY") ?? "";
            if (_apiKey.Length == 0) throw new NomadiaException(0, "no_key", "NOMADIA_TEST_API_KEY absente");
            var b = baseUrl ?? Environment.GetEnvironmentVariable("NOMADIA_BASE_URL");
            _baseUrl = (string.IsNullOrEmpty(b) ? TestUrl : b).TrimEnd('/');
        }

        private async Task<JsonDocument> PostAsync(string path, string json)
        {
            NomadiaException? last = null;
            for (var attempt = 0; attempt < 2; attempt++)   // une seule nouvelle tentative, sur 502/504/réseau
            {
                try
                {
                    using var req = new HttpRequestMessage(HttpMethod.Post, _baseUrl + path)
                    { Content = new StringContent(json, Encoding.UTF8, "application/json") };
                    req.Headers.Add("x-api-key", _apiKey);
                    req.Headers.Add("User-Agent", "FSM-API-Copilote/csharp");  // sans User-Agent, l'API répond 403
                    using var res = await Http.SendAsync(req);
                    var body = await res.Content.ReadAsStringAsync();
                    if ((int)res.StatusCode == 200) return JsonDocument.Parse(body);
                    string? code = null;
                    try { code = JsonDocument.Parse(body).RootElement.GetProperty("code").GetString(); } catch { }
                    last = new NomadiaException((int)res.StatusCode, code, body);
                    if ((int)res.StatusCode != 502 && (int)res.StatusCode != 504) throw last;  // 4xx : réessayer ne corrige rien
                }
                catch (HttpRequestException e) { last = new NomadiaException(0, "network", e.Message); }
                catch (TaskCanceledException e) { last = new NomadiaException(0, "timeout", e.Message); }
                await Task.Delay(1000);
            }
            throw last!;
        }

        /// <summary>POST /v1/schedule — coût : 5 + ressources × jobs planifiés crédits ; aucune erreur n'est facturée.</summary>
        public Task<JsonDocument> ScheduleAsync(string payloadJson) => PostAsync("/v1/schedule", payloadJson);

        /// <summary>POST /v1/geocode — {"addresses":[…]} de 1 à 100 adresses, 1 crédit par lot de 10.</summary>
        public Task<JsonDocument> GeocodeAsync(string requestJson) => PostAsync("/v1/geocode", requestJson);

        /// <summary>Nomadia si tout va bien, sinon l'ancienne logique : l'application ne casse jamais à cause de l'API.</summary>
        public async Task<object> ScheduleOrFallbackAsync<T>(string payloadJson, Func<T> legacy)
        {
            try { return await ScheduleAsync(payloadJson); } catch (Exception) { return legacy()!; }
        }
    }

    public static class Program
    {
        public static async Task<int> Main(string[] args)
        {
            Console.OutputEncoding = Encoding.UTF8;
            try
            {
                using var plan = await new NomadiaClient().ScheduleAsync(File.ReadAllText(args[0]));
                var s = plan.RootElement.GetProperty("summary");
                Console.WriteLine($"OK — jobs planifiés : {s.GetProperty("jobs_allocated")}/{s.GetProperty("jobs_submitted")} ; crédits : {plan.RootElement.GetProperty("usage").GetProperty("credits_consumed")}");
                return 0;
            }
            catch (NomadiaException e)
            {
                Console.WriteLine($"ERREUR — HTTP {e.Status} code={e.Code}");
                return e.Code == "no_key" ? 2 : 1;
            }
        }
    }
}
