<?php
/**
 * Client PHP (7.4+) du Scheduler API Nomadia (v1) — aucune extension requise (flux HTTP natifs).
 * Environnement de TEST par défaut. Clé : variable NOMADIA_TEST_API_KEY (jamais dans le code).
 * Démo : php nomadia.php payload.json        Laravel / Symfony : injecter NomadiaClient comme service.
 */
declare(strict_types=1);

final class NomadiaException extends RuntimeException
{
    public int $status; public ?string $apiCode; public $body;
    public function __construct(int $status, ?string $apiCode, $body = null)
    {
        parent::__construct("Nomadia HTTP $status " . ($apiCode ?? ''));
        $this->status = $status; $this->apiCode = $apiCode; $this->body = $body;
    }
}

final class NomadiaClient
{
    public const TEST_URL = 'https://scheduler-api-test.nomadia-app.com/api';
    private string $apiKey; private string $baseUrl;

    public function __construct(?string $apiKey = null, ?string $baseUrl = null)
    {
        $this->apiKey = $apiKey ?? (getenv('NOMADIA_TEST_API_KEY') ?: '');
        if ($this->apiKey === '') throw new NomadiaException(0, 'no_key', 'NOMADIA_TEST_API_KEY absente');
        $this->baseUrl = rtrim($baseUrl ?? (getenv('NOMADIA_BASE_URL') ?: self::TEST_URL), '/');
    }

    private function post(string $path, array $body): array
    {
        $last = null;
        for ($attempt = 0; $attempt < 2; $attempt++) {   // une seule nouvelle tentative, sur 502/504/réseau
            $ctx = stream_context_create(['http' => [
                'method' => 'POST', 'timeout' => 90, 'ignore_errors' => true,
                // User-Agent obligatoire : sans lui, l'API répond 403 (PHP n'en envoie pas par défaut)
                'header' => "Content-Type: application/json\r\nx-api-key: {$this->apiKey}\r\nUser-Agent: FSM-API-Copilote/php\r\n",
                'content' => json_encode($body, JSON_UNESCAPED_UNICODE),
            ]]);
            $raw = @file_get_contents($this->baseUrl . $path, false, $ctx);
            $status = 0;
            foreach ($http_response_header ?? [] as $h) {
                if (preg_match('#^HTTP/\S+\s+(\d{3})#', $h, $m)) $status = (int)$m[1];
            }
            $data = $raw !== false ? json_decode($raw, true) : null;
            if ($status === 200) return $data;
            $last = new NomadiaException($status, $status ? ($data['code'] ?? null) : 'network', $data);
            if ($status !== 0 && $status !== 502 && $status !== 504) throw $last;  // 4xx : réessayer ne corrige rien
            sleep(1);
        }
        throw $last;
    }

    /** POST /v1/schedule — coût : 5 + ressources × jobs planifiés crédits ; aucune erreur n'est facturée. */
    public function schedule(array $payload): array { return $this->post('/v1/schedule', $payload); }

    /** POST /v1/geocode — 1 à 100 adresses, 1 crédit par lot de 10. */
    public function geocode(array $addresses): array { return $this->post('/v1/geocode', ['addresses' => $addresses]); }

    /** Nomadia si tout va bien, sinon l'ancienne logique : l'application ne casse jamais à cause de l'API. */
    public function scheduleOrFallback(array $payload, callable $legacy)
    {
        try { return $this->schedule($payload); } catch (Throwable $e) { return $legacy(); }
    }
}

if (PHP_SAPI === 'cli' && realpath($argv[0] ?? '') === __FILE__ && isset($argv[1])) {
    try {
        $plan = (new NomadiaClient())->schedule(json_decode(file_get_contents($argv[1]), true));
        printf("OK — jobs planifiés : %d/%d ; crédits : %s\n", $plan['summary']['jobs_allocated'],
            $plan['summary']['jobs_submitted'], $plan['usage']['credits_consumed']);
    } catch (NomadiaException $e) {
        printf("ERREUR — HTTP %d code=%s\n", $e->status, $e->apiCode);
        exit($e->apiCode === 'no_key' ? 2 : 1);
    }
}
