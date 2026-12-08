<?php
declare(strict_types=1);

return [
    'ocs' => [
        ['name' => 'shopping#overview', 'url' => '/api/v1/overview', 'verb' => 'GET'],
        ['name' => 'shopping#writeTest', 'url' => '/api/v1/write-test', 'verb' => 'GET'],
        ['name' => 'shopping#setTestQuantity', 'url' => '/api/v1/write-test/quantity', 'verb' => 'POST'],
    ],
];
