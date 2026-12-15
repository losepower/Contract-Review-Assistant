param([Parameter(Mandatory=$true)][string]$CoreFile,[Parameter(Mandatory=$true)][string]$InputFile,[Parameter(Mandatory=$true)][string]$OutputFile)
$ErrorActionPreference='Stop'
# CoreFile is supplied by the local audit code after checksum verification, never by archive contents.
. $CoreFile
$records=[IO.File]::ReadAllText($InputFile,[Text.Encoding]::UTF8) | ConvertFrom-Json
$results=@()
foreach ($record in $records) {
    $script:RuleToolCalls=@(); $findings=@(); $attempts=@()
    foreach ($request in $record.input.requests) {
        $finding=$null; $lastError='No valid extraction.'
        foreach ($call in @($record.run.calls | Where-Object {$_.category -ceq $request.category})) {
            $accepted=$false; $errorText=''
            try {
                if ($call.http_status -ne 200 -or $call.transport_error) { throw 'Replay requires a successful recorded transport.' }
                $envelope=$call.response_body | ConvertFrom-Json
                $rawText=[string]$envelope.choices[0].message.content
                $jsonText=$rawText.Trim()
                if ($jsonText.StartsWith('```')) { $jsonText=[regex]::Replace($jsonText,'^```(?:json)?\s*|\s*```$','') }
                $extraction=$jsonText | ConvertFrom-Json
                $finding=Convert-ExtractionToFinding $extraction $request $record.input.policy
                $accepted=$true
            } catch { $errorText=$_.Exception.Message; $lastError=$errorText }
            $attempts += [ordered]@{category=$request.category;attempt=$call.attempt;accepted=$accepted;error=$errorText}
        }
        if ($null -eq $finding) { $finding=New-UnresolvedFinding $request.category $lastError }
        $findings += $finding
    }
    $results += [ordered]@{contract_id=$record.input.contract_id;findings=@($findings);attempts=@($attempts);tools=@($script:RuleToolCalls)}
}
[IO.File]::WriteAllText($OutputFile,(ConvertTo-Json -InputObject @($results) -Depth 35),(New-Object Text.UTF8Encoding($false)))
Write-Output ('Offline replay completed: '+$results.Count+' contracts; no network requests.')
