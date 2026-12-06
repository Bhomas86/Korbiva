<?php
declare(strict_types=1);

use OCA\KorbivaPilot\Service\PilotList;

require __DIR__ . '/../korbiva_pilot/lib/Service/PilotList.php';

function check(bool $valid, string $test): void {
    if (!$valid) {
        throw new RuntimeException("Fehlgeschlagen: $test");
    }
    echo "$test: OK\n";
}

$data = PilotList::seed();
$input = [];
for ($i = 1; $i <= 8; $i++) {
    $input[] = ['id' => sprintf('%032x', $i), 'item' => $i, 'expected_revision' => 0, 'checked' => true];
}
$batch = PilotList::validateBatch($input);
$first = PilotList::apply($data, 0, 'account-a', $batch);
check($first['version'] === 8 && count($first['results']) === 8
    && array_column($first['results'], 'status') === array_fill(0, 8, 'confirmed')
    && array_column($first['data']['items'], 'checked') === array_fill(0, 8, true), 'Acht Bestätigungen');

$replay = PilotList::apply($first['data'], 8, 'account-a', $batch);
check(!$replay['changed'] && $replay['version'] === 8 && $replay['results'] === $first['results'], 'Identische Wiederholung');
$changed = $batch[0];
$changed['checked'] = false;
$result = PilotList::apply($first['data'], 8, 'account-a', [$changed]);
check(!$result['changed'] && $result['results'][0]['status'] === 'operation_id_conflict', 'Abweichender Auftrag mit derselben ID');
$foreign = PilotList::apply($first['data'], 8, 'account-b', [$batch[0]]);
check(!$foreign['changed'] && !isset($foreign['results'][0]['item']), 'Fremde Bestätigung bleibt privat');

$conflict = ['id' => str_repeat('a', 32), 'item' => 1, 'expected_revision' => 0, 'checked' => false];
$valid = ['id' => str_repeat('b', 32), 'item' => 2, 'expected_revision' => 1, 'checked' => false];
$mixed = PilotList::apply($first['data'], 8, 'account-b', PilotList::validateBatch([$conflict, $valid]));
check(array_column($mixed['results'], 'status') === ['revision_conflict', 'confirmed']
    && $mixed['version'] === 9 && $mixed['data']['items'][1]['checked']
    && !$mixed['data']['items'][2]['checked'], 'Konflikt sperrt nur den betroffenen Artikel');

$invalid = [
    null, [], array_fill(0, 33, $input[0]), [$input[0], $input[0]],
    [array_replace($input[0], ['revision' => 0])],
    [array_replace($input[0], ['checked' => 'true'])],
    [array_replace($input[0], ['item' => 9])],
    [array_replace($input[0], ['expected_revision' => -1])],
];
$rejected = 0;
foreach ($invalid as $value) {
    try {
        PilotList::validateBatch($value);
    } catch (InvalidArgumentException) {
        $rejected++;
    }
}
check($rejected === count($invalid), 'Ungültige Eingaben vollständig abgewiesen');

$full = $first['data'];
$full['receipts'] += array_fill_keys(range(1, PilotList::MAX_RECEIPTS - 8), []);
try {
    PilotList::apply($full, 8, 'account-b', [$valid]);
    check(false, 'Begrenzter Testbestand');
} catch (OverflowException) {
    check(true, 'Begrenzter Testbestand');
}
