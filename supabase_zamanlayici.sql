-- Günlük taramayı her gece 03:13'te (Türkiye) başlatan Supabase zamanlayıcısı.
--
-- Neden: GitHub'ın kendi zamanlanmış görevleri saatlerce gecikiyor, bazen hiç çalışmıyor (11-12.12.2026).
-- Elle başlatılan çalışmalar (workflow_dispatch) ise hemen başlıyor. Supabase'in pg_cron'u her gece
-- tam saatinde GitHub'a "taramayı başlat" der (otomatik=evet: o gün zaten tarandıysa tekrar taramaz).
--
-- KURULUM (Supabase web > SQL Editor; SSMS'de değil):
--   1) Önce SADECE aşağıdaki "1. ADIM" satırını çalıştır; tırnak içine GitHub anahtarını yapıştır.
--      Anahtar şifreli kasada (Vault) saklanır; bu dosyaya ASLA yazma, commit'leme.
--   2) Sonra "2. ADIM"ın tamamını çalıştır.
-- pg_cron saatleri UTC: '13 0 * * *' = 00:13 UTC = 03:13 Türkiye.

-- 1. ADIM (anahtarı tırnak içine yapıştırıp sadece bu satırı çalıştır):
-- select vault.create_secret('BURAYA_GITHUB_ANAHTARI', 'github_tarama_anahtari');

-- 2. ADIM:
create extension if not exists pg_cron;
create extension if not exists pg_net;

-- Aynı adla önceden kurulmuşsa önce kaldır (tekrar çalıştırılabilsin)
select cron.unschedule(jobid) from cron.job where jobname = 'gunluk-tarama';

select cron.schedule(
  'gunluk-tarama',
  '13 0 * * *',
  $$
  select net.http_post(
    url := 'https://api.github.com/repos/Samet1636/indirim-takip/actions/workflows/daily.yml/dispatches',
    headers := jsonb_build_object(
      'Authorization', 'Bearer ' || (select decrypted_secret from vault.decrypted_secrets
                                     where name = 'github_tarama_anahtari' limit 1),
      'Accept', 'application/vnd.github+json',
      'User-Agent', 'indirim-takip-zamanlayici',
      'Content-Type', 'application/json'
    ),
    body := '{"ref": "main", "inputs": {"otomatik": "evet"}}'::jsonb
  );
  $$
);

-- KONTROL (isteğe bağlı):
--   select jobname, schedule, active from cron.job;                       -- görev kurulu mu
--   select status_code, created from net._http_response order by created desc limit 5;
--                                                                         -- GitHub'ın cevabı: 204 = başarılı
-- HEMEN DENEMEK İÇİN (tarama başlatır!): 2. ADIM'daki select net.http_post(...) kısmını tek başına çalıştır.
