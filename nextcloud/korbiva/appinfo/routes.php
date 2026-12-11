<?php
declare(strict_types=1);

return [
    'routes' => [
        ['name' => 'admin#createGroup', 'url' => '/admin/group', 'verb' => 'POST'],
        ['name' => 'admin#findUsers', 'url' => '/admin/users', 'verb' => 'GET'],
        ['name' => 'admin#setMembership', 'url' => '/admin/membership', 'verb' => 'POST'],
    ],
    'ocs' => [
        ['name' => 'shopping#overview', 'url' => '/api/v1/overview', 'verb' => 'GET'],
        ['name' => 'shopping#writeTest', 'url' => '/api/v1/write-test', 'verb' => 'GET'],
        ['name' => 'shopping#setTestQuantity', 'url' => '/api/v1/write-test/quantity', 'verb' => 'POST'],
        ['name' => 'shopping#batchTest', 'url' => '/api/v1/write-test/batch', 'verb' => 'GET'],
        ['name' => 'shopping#applyTestBatch', 'url' => '/api/v1/write-test/batch', 'verb' => 'POST'],
        ['name' => 'shopping#shoppingTest', 'url' => '/api/v1/shopping-test', 'verb' => 'GET'],
        ['name' => 'shopping#applyShoppingTest', 'url' => '/api/v1/shopping-test', 'verb' => 'POST'],
    ],
];
