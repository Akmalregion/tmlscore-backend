# TMLScore runtime smoke test — debts / savings / sms / zakat / simulator slider
$ErrorActionPreference = 'Stop'
$base = 'http://localhost:8000'
$script:passed = 0
$script:failed = 0

function Report($name, $ok, $detail) {
    if ($ok) { $script:passed++; Write-Host ("  PASS  {0}" -f $name) -ForegroundColor Green }
    else { $script:failed++; Write-Host ("  FAIL  {0}  -> {1}" -f $name, $detail) -ForegroundColor Red }
}

function Req($method, $path, $headers, $body) {
    $args = @{ Method = $method; Uri = ($base + $path); Headers = $headers; TimeoutSec = 40 }
    if ($null -ne $body) {
        $args.ContentType = 'application/json'
        $args.Body = ($body | ConvertTo-Json -Depth 6 -Compress)
    }
    return Invoke-RestMethod @args
}

function Step($name, [scriptblock]$block) {
    try { & $block; Report $name $true '' }
    catch {
        $msg = $_.Exception.Message
        try {
            if ($_.Exception.Response) {
                $reader = New-Object System.IO.StreamReader($_.Exception.Response.GetResponseStream())
                $msg += ' | ' + $reader.ReadToEnd()
            }
        } catch {}
        Report $name $false $msg
    }
}

Write-Host '== 0. Auth (register + login) =='
$email = 'smoke.' + ([guid]::NewGuid().ToString('N').Substring(0, 10)) + '@test.io'
$script:reg = Req 'POST' '/auth/register' @{} @{
    first_name = 'Smoke'; last_name = 'Test'; email = $email; phone = '+998901234567'
    birth_date = '1995-05-10'; passport_number = ('SM' + [guid]::NewGuid().ToString('N').Substring(0, 8).ToUpper())
    monthly_income = 5000000; employment_status = 'employed'; password = 'SecurePass123!'
}
$login = Req 'POST' '/auth/login' @{} @{ email = $email; password = 'SecurePass123!' }
$token = $login.access_token
if (-not $token) { throw 'no access_token returned' }
$H = @{ Authorization = 'Bearer ' + $token }
Write-Host ("  user: {0}  token: {1}..." -f $email, $token.Substring(0, 12))

Write-Host '== 1. Debts =='
Step 'create borrowed debt' {
    $script:d1 = Req 'POST' '/debts' $H @{ direction = 'borrowed'; counterparty = 'Ipak Yoli Bank'; amount = 4000000; due_date = '2026-12-01'; description = 'Avto krediti' }
    if (-not $d1.id) { throw 'no id' }
}
Step 'create lent debt' {
    $script:d2 = Req 'POST' '/debts' $H @{ direction = 'lent'; counterparty = 'Ali Karimov'; amount = 1000000 }
    if (-not $d2.id) { throw 'no id' }
}
Step 'GET /debts?direction=borrowed' {
    $r = Req 'GET' '/debts?direction=borrowed' $H $null
    if ($r.total -ne 1) { throw ('expected 1 borrowed, got ' + $r.total) }
}
Step 'GET /debts?status=active returns both' {
    $r = Req 'GET' '/debts?status=active' $H $null
    if ($r.total -ne 2) { throw ('expected 2 active, got ' + $r.total) }
}
Step 'summary totals (active_count=2 regression)' {
    $s = Req 'GET' '/debts/summary' $H $null
    if ([decimal]$s.total_borrowed -ne [decimal]4000000) { throw 'total_borrowed' }
    if ([decimal]$s.total_lent -ne [decimal]1000000) { throw 'total_lent' }
    if ([decimal]$s.total_payable -ne [decimal]4000000) { throw 'total_payable' }
    if ($s.active_count -ne 2) { throw ('active_count=' + $s.active_count) }
}
Step 'pay 1,000,000 on borrowed debt' {
    $p = Req 'POST' ("/debts/{0}/pay" -f $d1.id) $H @{ amount = 1000000 }
    if ([decimal]$p.remaining -ne [decimal]3000000) { throw ('remaining=' + $p.remaining) }
    if ($p.status -ne 'active') { throw ('status=' + $p.status) }
}
Step 'overpayment rejected (400)' {
    $rejected = $false

Write-Host '== 2. Savings goals =='
Step 'create goal A (Avto, 10M)' {
    $script:gA = Req 'POST' '/savings/goals' $H @{ title = 'Avto uchun'; target_amount = 10000000; monthly_target = 500000 }
    if (-not $gA.id) { throw 'no id' }
}
Step 'contribute 4M -> progress 0.4' {
    $g = Req 'POST' ("/savings/goals/{0}/contribute" -f $gA.id) $H @{ amount = 4000000 }
    if ([decimal]$g.current_amount -ne [decimal]4000000) { throw ('current=' + $g.current_amount) }
    if ([double]$g.progress -ne 0.4) { throw ('progress=' + $g.progress) }
}
Step 'contribute 6M -> completed' {
    $g = Req 'POST' ("/savings/goals/{0}/contribute" -f $gA.id) $H @{ amount = 6000000 }
    if ($g.status -ne 'completed') { throw ('status=' + $g.status) }
    if ([double]$g.progress -lt 1.0) { throw ('progress=' + $g.progress) }
}
Step 'create goal B (Haj, 5M) + contribute 1M' {
    $script:gB = Req 'POST' '/savings/goals' $H @{ title = 'Haj sayohati'; target_amount = 5000000 }
    $g = Req 'POST' ("/savings/goals/{0}/contribute" -f $gB.id) $H @{ amount = 1000000 }
    if ($g.status -ne 'active') { throw ('status=' + $g.status) }
}
Step 'goals summary (saved=11M, 1 completed)' {
    $s = Req 'GET' '/savings/goals/summary' $H $null
    if ([decimal]$s.total_saved -ne [decimal]11000000) { throw ('total_saved=' + $s.total_saved) }
    if ($s.completed_count -ne 1) { throw ('completed_count=' + $s.completed_count) }
    if ($s.active_count -ne 1) { throw ('active_count=' + $s.active_count) }
}
Step 'GET /savings/goals?status=completed' {
    $r = Req 'GET' '/savings/goals?status=completed' $H $null
    if ($r.total -ne 1) { throw ('expected 1 completed, got ' + $r.total) }
}
Step 'over-contribute rejected (400)' {
    $rejected = $false
    try { Req 'POST' ("/savings/goals/{0}/contribute" -f $gA.id) $H @{ amount = 99999999 } } catch { $rejected = ($_.Exception.Response.StatusCode -eq 400) }
    if (-not $rejected) { throw 'expected 400' }
}

Write-Host '== 3. SMS import =='
$smsExpense = "UZCARD 8600****5678. XARID. Summa: 45 000.00 so'm. QOLDIQ: 250 000.00. 12.03.2025 14:05 Korzinka"
$smsIncome = "HUMO. PUL KELIB TUSHDI. Summa: 500 000 000.00 UZS. 8600****1234. QOLDIQ: 600 000 000.00."
Step 'sms parse-preview (expense)' {
    $r = Req 'POST' '/sms/parse-preview' $H @{ text = $smsExpense }
    if (-not $r.success) { throw $r.message }
    if ($r.parsed.transaction_type -ne 'expense') { throw ('type=' + $r.parsed.transaction_type) }
    if ([decimal]$r.parsed.amount -ne [decimal]45000) { throw ('amount=' + $r.parsed.amount) }
}
Step 'sms parse -> transaction created' {
    $r = Req 'POST' '/sms/parse' $H @{ text = $smsExpense }
    if (-not $r.success) { throw $r.message }
    if (-not $r.transaction_id) { throw 'no transaction_id' }
}
Step 'sms duplicate skipped' {
    $r = Req 'POST' '/sms/parse' $H @{ text = $smsExpense }
    if (-not $r.success) { throw $r.message }
    if ($r.transaction_id) { throw 'duplicate created a new txn' }
    if ($r.message -notmatch 'dublikat|duplicate') { throw ('msg=' + $r.message) }
}
Step 'sms parse income 500M' {
    $r = Req 'POST' '/sms/parse' $H @{ text = $smsIncome }
    if (-not $r.success) { throw $r.message }
    if ($r.parsed.transaction_type -ne 'income') { throw ('type=' + $r.parsed.transaction_type) }
}

Write-Host '== 4. Zakat =='
Step 'zakat calculate (default gold price)' {
    $script:z = Req 'GET' '/zakat/calculate' $H $null
    if ([decimal]$z.nisab_amount -ne [decimal](85 * 1200000)) { throw ('nisab=' + $z.nisab_amount) }
    if ([decimal]$z.total_debts -ne [decimal]3000000) { throw ('total_debts=' + $z.total_debts) }
}
Step 'zakat with gold_price_per_gram override' {
    $z2 = Req 'GET' '/zakat/calculate?gold_price_per_gram=1500000' $H $null
    if ([decimal]$z2.nisab_amount -ne [decimal](85 * 1500000)) { throw ('nisab=' + $z2.nisab_amount) }
}
Step 'zakat payable given 500M balance + savings - debts' {
    # balance ~500,955,000 + savings 11,000,000 - outstanding debt 3,000,000 => net >= 102M nisab
    $z3 = Req 'GET' '/zakat/calculate' $H $null
    if (-not $z3.nisab_met) { throw 'nisab_met should be true' }
    if ([decimal]$z3.zakat_amount -le 0) { throw ('zakat_amount=' + $z3.zakat_amount) }
}

Write-Host '== 5. Simulator slider (savings_goal_progress_pct) =='
Step 'simulate baseline has savings_goals factor' {
    $script:sim0 = Req 'GET' '/credit-scores/simulate' $H $null
    $f = $sim0.factors | Where-Object { $_.key -eq 'savings_goals' }
    if (-not $f) { throw 'savings_goals factor missing' }
}
Step 'simulate?expense_change_pct=-30 raises score' {
    $sim = Req 'GET' '/credit-scores/simulate?expense_change_pct=-30&history_months=3' $H $null
    if ($sim.simulated_score -le $sim.current_score) { throw 'score did not improve' }
}
Step 'simulate?savings_goal_progress_pct=80 raises savings_goals subscore' {
    $baseSim = Req 'GET' '/credit-scores/simulate' $H $null
    $simSim = Req 'GET' '/credit-scores/simulate?savings_goal_progress_pct=80' $H $null
    $fb = @($baseSim.factors | Where-Object { $_.key -eq 'savings_goals' })
    $fs = @($simSim.factors | Where-Object { $_.key -eq 'savings_goals' })
    if ($fb.Count -ne 1 -or $fs.Count -ne 1) { throw 'savings_goals factor missing' }
    if ([int]$fs[0].simulated_subscore -le [int]$fb[0].simulated_subscore) {
        throw ('subscore {0} -> {1}' -f $fb[0].simulated_subscore, $fs[0].simulated_subscore)
    }
}

Write-Host ''
Write-Host ("SMOKE RESULT: {0} passed, {1} failed" -f $script:passed, $script:failed)
if ($script:failed -gt 0) { exit 1 }
exit 0


    try { Req 'POST' ("/debts/{0}/pay" -f $d1.id) $H @{ amount = 99999999 } } catch { $rejected = ($_.Exception.Response.StatusCode -eq 400) }
    if (-not $rejected) { throw 'expected 400' }
}
Step 'GET /debts?direction=lent' {
    $r = Req 'GET' '/debts?direction=lent' $H $null
    if ($r.total -ne 1) { throw ('expected 1 lent, got ' + $r.total) }
}
