# Client Ruby (2.7+) du Scheduler API Nomadia (v1) — bibliothèque standard uniquement.
# Environnement de TEST par défaut. Clé : variable NOMADIA_TEST_API_KEY (jamais dans le code).
# Démo : ruby nomadia.rb payload.json        Rails : config/initializers ou un service objet.
require "json"
require "net/http"
require "uri"

module Nomadia
  TEST_URL = "https://scheduler-api-test.nomadia-app.com/api"

  class Error < StandardError
    attr_reader :status, :code, :body
    def initialize(status, code, body = nil)
      @status, @code, @body = status, code, body
      super("Nomadia HTTP #{status} #{code}")
    end
  end

  class Client
    def initialize(api_key: ENV["NOMADIA_TEST_API_KEY"], base_url: ENV["NOMADIA_BASE_URL"])
      raise Error.new(0, "no_key", "NOMADIA_TEST_API_KEY absente") if api_key.to_s.empty?
      @api_key = api_key
      @base_url = (base_url.to_s.empty? ? TEST_URL : base_url).chomp("/")
    end

    # POST /v1/schedule — coût : 5 + ressources × jobs planifiés crédits ; aucune erreur n'est facturée.
    def schedule(payload)
      post("/v1/schedule", payload)
    end

    # POST /v1/geocode — 1 à 100 adresses, 1 crédit par lot de 10.
    def geocode(addresses)
      post("/v1/geocode", { addresses: addresses })
    end

    # Nomadia si tout va bien, sinon l'ancienne logique : l'application ne casse jamais à cause de l'API.
    def schedule_or_fallback(payload)
      schedule(payload)
    rescue StandardError
      yield
    end

    private

    def post(path, body)
      last = nil
      2.times do # une seule nouvelle tentative, sur 502/504/réseau
        begin
          uri = URI(@base_url + path)
          req = Net::HTTP::Post.new(uri, "Content-Type" => "application/json", "x-api-key" => @api_key)
          req.body = JSON.generate(body)
          res = Net::HTTP.start(uri.host, uri.port, use_ssl: uri.scheme == "https", read_timeout: 90) { |h| h.request(req) }
          data = (JSON.parse(res.body) rescue {})
          return data if res.code.to_i == 200
          last = Error.new(res.code.to_i, data["code"], data)
          raise last unless [502, 504].include?(res.code.to_i) # 4xx : réessayer ne corrige rien
        rescue SocketError, SystemCallError, Net::OpenTimeout, Net::ReadTimeout => e
          last = Error.new(0, "network", e.message)
        end
        sleep 1
      end
      raise last
    end
  end
end

if $PROGRAM_NAME == __FILE__ && ARGV[0]
  begin
    plan = Nomadia::Client.new.schedule(JSON.parse(File.read(ARGV[0])))
    s = plan["summary"]
    puts "OK — jobs planifiés : #{s['jobs_allocated']}/#{s['jobs_submitted']} ; crédits : #{plan['usage']['credits_consumed']}"
  rescue Nomadia::Error => e
    puts "ERREUR — HTTP #{e.status} code=#{e.code}"
    exit(e.code == "no_key" ? 2 : 1)
  end
end
