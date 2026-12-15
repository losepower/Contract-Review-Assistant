function Convert-JudgeReply {
 param([string]$Text)
 $textValue=$Text.Trim()
 if ($textValue.StartsWith('```')) {$textValue=[regex]::Replace($textValue,'^```(?:json)?\s*|\s*```$','')}
 $x=$textValue | ConvertFrom-Json
 if ($null -eq $x -or $x -is [Array]) {throw 'SCHEMA: one JSON object is required.'}
 $keys=@($x.PSObject.Properties.Name)
 if ($keys.Count -ne 2 -or $keys -notcontains 'verdict' -or $keys -notcontains 'reason') {throw 'SCHEMA: exactly verdict and reason are required.'}
 if (@('PASS','FAIL') -cnotcontains $x.verdict) {throw 'SCHEMA: verdict must be PASS or FAIL.'}
 if (-not ($x.reason -is [string]) -or [string]::IsNullOrWhiteSpace($x.reason)) {throw 'SCHEMA: a nonempty reason is required.'}
 return [ordered]@{verdict=$x.verdict;reason=$x.reason}
}
function Get-JudgeMetrics {
 param([Array]$References,[Array]$Records)
 $correct=0;$valid=0;$agree=0;$left=@{};$right=@{};$n=$References.Count
 foreach ($reference in $References) {
  $hit=@($Records | Where-Object {$_.case_id -ceq $reference.case_id})
  $predicted='INVALID'
  if ($hit.Count -eq 1 -and -not $hit[0].error -and @('PASS','FAIL') -ccontains $hit[0].verdict) {$predicted=[string]$hit[0].verdict;$valid++}
  $expected=[string]$reference.expected_verdict
  if (-not $left.ContainsKey($expected)) {$left[$expected]=0};$left[$expected]++
  if (-not $right.ContainsKey($predicted)) {$right[$predicted]=0};$right[$predicted]++
  if ($expected -ceq $predicted) {$correct++;$agree++}
 }
 $accuracy=$null;$kappa=$null;$chance=$null
 if ($n -gt 0) {
  $accuracy=$correct/[double]$n;$chance=0.0
  foreach ($key in $left.Keys) {if ($right.ContainsKey($key)) {$chance+=$left[$key]*$right[$key]/[double]($n*$n)}}
  if ([Math]::Abs(1-$chance) -gt .000000001) {$kappa=($accuracy-$chance)/(1-$chance)}
 }
 return [ordered]@{cases=$n;valid_verdicts=$valid;invalid_or_missing=$n-$valid;correct=$correct;accuracy_all_cases=$accuracy;kappa_all_cases_invalid_as_third_label=$kappa;expected_agreement=$chance;
  label_origin='controlled_synthetic_fixture';independent_human_agreement=$false;note='Invalid and missing verdicts remain incorrect in the denominator. This is judge-versus-synthetic-reference agreement, not agreement between human reviewers.'}
}
