// Client Go du Scheduler API Nomadia (v1) — bibliothèque standard uniquement.
// Environnement de TEST par défaut. Clé : variable NOMADIA_TEST_API_KEY (jamais dans le code).
// Démo : go run nomadia.go payload.json
package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"strings"
	"time"
)

const TestURL = "https://scheduler-api-test.nomadia-app.com/api"

// NomadiaError : se fier à Code (stable), jamais au texte de l'erreur.
type NomadiaError struct {
	Status int
	Code   string
	Body   []byte
}

func (e *NomadiaError) Error() string { return fmt.Sprintf("Nomadia HTTP %d %s", e.Status, e.Code) }

// Plan : sous-ensemble typé de la réponse (summary, usage, unallocated_job_reasons ; routes en brut).
type Plan struct {
	Summary struct {
		JobsSubmitted int     `json:"jobs_submitted"`
		JobsAllocated int     `json:"jobs_allocated"`
		WorkTime      string  `json:"work_time"`   // durée ISO 8601, ex. "PT6H30M"
		TravelTime    string  `json:"travel_time"` // durée ISO 8601
		Distance      float64 `json:"distance_in_metres"`
		LateStarts    int     `json:"late_starts"`
	} `json:"summary"`
	Routes  []json.RawMessage `json:"routes"`
	Unalloc []struct {
		JobID  string `json:"job_id"`
		Reason string `json:"unallocated_reason"`
	} `json:"unallocated_job_reasons"`
	Usage struct {
		CreditsConsumed float64 `json:"credits_consumed"`
		CreditBalance   float64 `json:"credit_balance"`
		Plan            string  `json:"plan"`
	} `json:"usage"`
}

type Client struct {
	APIKey, BaseURL string
	HTTP            *http.Client
}

func NewClient() (*Client, error) {
	key := os.Getenv("NOMADIA_TEST_API_KEY")
	if key == "" {
		return nil, &NomadiaError{Code: "no_key"}
	}
	base := os.Getenv("NOMADIA_BASE_URL")
	if base == "" {
		base = TestURL
	}
	return &Client{APIKey: key, BaseURL: strings.TrimRight(base, "/"), HTTP: &http.Client{Timeout: 90 * time.Second}}, nil
}

func (c *Client) post(path string, body []byte) ([]byte, error) {
	var last error
	for attempt := 0; attempt < 2; attempt++ { // une seule nouvelle tentative, sur 502/504/réseau
		req, _ := http.NewRequest("POST", c.BaseURL+path, bytes.NewReader(body))
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("x-api-key", c.APIKey)
		res, err := c.HTTP.Do(req)
		if err != nil {
			last = &NomadiaError{Code: "network", Body: []byte(err.Error())}
		} else {
			data, _ := io.ReadAll(res.Body)
			res.Body.Close()
			if res.StatusCode == 200 {
				return data, nil
			}
			var e struct{ Code string `json:"code"` }
			_ = json.Unmarshal(data, &e)
			last = &NomadiaError{Status: res.StatusCode, Code: e.Code, Body: data}
			if res.StatusCode != 502 && res.StatusCode != 504 { // 4xx : réessayer ne corrige rien
				return nil, last
			}
		}
		time.Sleep(time.Second)
	}
	return nil, last
}

// Schedule : POST /v1/schedule — coût 5 + ressources × jobs planifiés ; aucune erreur n'est facturée.
func (c *Client) Schedule(payload []byte) (*Plan, []byte, error) {
	raw, err := c.post("/v1/schedule", payload)
	if err != nil {
		return nil, nil, err
	}
	var p Plan
	if err := json.Unmarshal(raw, &p); err != nil {
		return nil, raw, err
	}
	return &p, raw, nil
}

// Geocode : POST /v1/geocode — 1 à 100 adresses, 1 crédit par lot de 10.
func (c *Client) Geocode(addresses []map[string]string) ([]byte, error) {
	body, _ := json.Marshal(map[string]any{"addresses": addresses})
	return c.post("/v1/geocode", body)
}

// ScheduleOrFallback : Nomadia si tout va bien, sinon l'ancienne logique (l'application ne casse jamais).
func ScheduleOrFallback[T any](c *Client, payload []byte, legacy func() T) (*Plan, T, error) {
	var zero T
	p, _, err := c.Schedule(payload)
	if err != nil {
		return nil, legacy(), err
	}
	return p, zero, nil
}

func main() {
	if len(os.Args) < 2 {
		fmt.Println("usage : go run nomadia.go payload.json")
		os.Exit(2)
	}
	c, err := NewClient()
	if err == nil {
		var payload []byte
		payload, err = os.ReadFile(os.Args[1])
		if err == nil {
			var p *Plan
			p, _, err = c.Schedule(payload)
			if err == nil {
				fmt.Printf("OK — jobs planifiés : %d/%d ; crédits : %g\n", p.Summary.JobsAllocated, p.Summary.JobsSubmitted, p.Usage.CreditsConsumed)
				return
			}
		}
	}
	var ne *NomadiaError
	if errors.As(err, &ne) {
		fmt.Printf("ERREUR — HTTP %d code=%s\n", ne.Status, ne.Code)
		if ne.Code == "no_key" {
			os.Exit(2)
		}
	} else {
		fmt.Printf("ERREUR — %v\n", err)
	}
	os.Exit(1)
}
