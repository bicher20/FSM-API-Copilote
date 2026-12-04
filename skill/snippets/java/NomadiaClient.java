import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.function.Supplier;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Client Java (11+) du Scheduler API Nomadia (v1) — aucune dépendance (java.net.http).
 * Environnement de TEST par défaut. Clé : variable NOMADIA_TEST_API_KEY (jamais dans le code).
 * Le payload et la réponse sont du JSON brut (String) : branchez votre bibliothèque JSON (Jackson, Gson…).
 * Démo : java NomadiaClient.java payload.json
 */
public class NomadiaClient {
    public static final String TEST_URL = "https://scheduler-api-test.nomadia-app.com/api";

    public static class NomadiaException extends RuntimeException {
        public final int status; public final String code; public final String body;
        public NomadiaException(int status, String code, String body) {
            super("Nomadia HTTP " + status + " " + (code == null ? "" : code)); this.status = status; this.code = code; this.body = body;
        }
    }

    private final String apiKey, baseUrl;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(15)).build();

    public NomadiaClient() { this(System.getenv("NOMADIA_TEST_API_KEY"), System.getenv("NOMADIA_BASE_URL")); }
    public NomadiaClient(String apiKey, String baseUrl) {
        if (apiKey == null || apiKey.isEmpty()) throw new NomadiaException(0, "no_key", "NOMADIA_TEST_API_KEY absente");
        this.apiKey = apiKey;
        this.baseUrl = (baseUrl == null || baseUrl.isEmpty() ? TEST_URL : baseUrl).replaceAll("/$", "");
    }

    private String post(String path, String json) {
        RuntimeException last = null;
        for (int attempt = 0; attempt < 2; attempt++) {   // une seule nouvelle tentative, sur 502/504/réseau
            try {
                HttpRequest req = HttpRequest.newBuilder(URI.create(baseUrl + path)).timeout(Duration.ofSeconds(90))
                        .header("Content-Type", "application/json").header("x-api-key", apiKey)
                        .POST(HttpRequest.BodyPublishers.ofString(json)).build();
                HttpResponse<String> res = http.send(req, HttpResponse.BodyHandlers.ofString());
                if (res.statusCode() == 200) return res.body();
                last = new NomadiaException(res.statusCode(), field(res.body(), "code"), res.body());
                if (res.statusCode() != 502 && res.statusCode() != 504) throw last;  // 4xx : réessayer ne corrige rien
            } catch (IOException e) {
                last = new NomadiaException(0, "network", e.getMessage());
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt(); throw new NomadiaException(0, "interrupted", e.getMessage());
            }
            try { Thread.sleep(1000); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
        }
        throw last;
    }

    /** POST /v1/schedule — coût : 5 + ressources × jobs planifiés crédits ; aucune erreur n'est facturée. */
    public String schedule(String payloadJson) { return post("/v1/schedule", payloadJson); }

    /** POST /v1/geocode — {"addresses":[…]} de 1 à 100 adresses, 1 crédit par lot de 10. */
    public String geocode(String addressesRequestJson) { return post("/v1/geocode", addressesRequestJson); }

    /** Nomadia si tout va bien, sinon l'ancienne logique : l'application ne casse jamais à cause de l'API. */
    public <T> Object scheduleOrFallback(String payloadJson, Supplier<T> legacy) {
        try { return schedule(payloadJson); } catch (RuntimeException e) { return legacy.get(); }
    }

    /** Extraction minimale d'un champ scalaire (démo) — utilisez une vraie bibliothèque JSON en production. */
    static String field(String json, String name) {
        Matcher m = Pattern.compile("\"" + name + "\"\\s*:\\s*\"?([^\",}]*)").matcher(json == null ? "" : json);
        return m.find() ? m.group(1).trim() : null;
    }

    public static void main(String[] args) throws IOException {
        try {
            String plan = new NomadiaClient().schedule(Files.readString(Path.of(args[0])));
            System.out.println("OK — jobs planifiés : " + field(plan, "jobs_allocated") + "/" + field(plan, "jobs_submitted")
                    + " ; crédits : " + field(plan, "credits_consumed"));
        } catch (NomadiaException e) {
            System.out.println("ERREUR — HTTP " + e.status + " code=" + e.code);
            System.exit("no_key".equals(e.code) ? 2 : 1);
        }
    }
}
