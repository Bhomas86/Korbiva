<?php
declare(strict_types=1);

return [
    'routes' => [
        ['name' => 'admin#createGroup', 'url' => '/admin/group', 'verb' => 'POST'],
        ['name' => 'admin#findUsers', 'url' => '/admin/users', 'verb' => 'GET'],
        ['name' => 'admin#setMembership', 'url' => '/admin/membership', 'verb' => 'POST'],
        ['name' => 'admin#prepareList', 'url' => '/admin/list', 'verb' => 'POST'],
    ],
    'ocs' => [
        ['name' => 'shopping#generalList', 'url' => '/api/v1/list', 'verb' => 'GET'],
        ['name' => 'shopping#addListItem', 'url' => '/api/v1/list/items', 'verb' => 'POST'],
        ['name' => 'shopping#planning', 'url' => '/api/v1/list/planning', 'verb' => 'GET'],
        ['name' => 'shopping#applyPlanning', 'url' => '/api/v1/list/planning', 'verb' => 'POST'],
        ['name' => 'shopping#storeLogo', 'url' => '/api/v1/list/logos/{storeId}/{digest}', 'verb' => 'GET'],
        ['name' => 'shopping#checkout', 'url' => '/api/v1/list/checkout/{id}', 'verb' => 'GET'],
        ['name' => 'shopping#archive', 'url' => '/api/v1/list/archive/{before}/{storeId}', 'verb' => 'GET'],
        ['name' => 'shopping#learning', 'url' => '/api/v1/list/learning', 'verb' => 'GET'],
        ['name' => 'shopping#overview', 'url' => '/api/v1/overview', 'verb' => 'GET'],
        ['name' => 'shopping#writeTest', 'url' => '/api/v1/write-test', 'verb' => 'GET'],
        ['name' => 'shopping#setTestQuantity', 'url' => '/api/v1/write-test/quantity', 'verb' => 'POST'],
        ['name' => 'shopping#batchTest', 'url' => '/api/v1/write-test/batch', 'verb' => 'GET'],
        ['name' => 'shopping#applyTestBatch', 'url' => '/api/v1/write-test/batch', 'verb' => 'POST'],
        ['name' => 'shopping#shoppingTest', 'url' => '/api/v1/shopping-test', 'verb' => 'GET'],
        ['name' => 'shopping#applyShoppingTest', 'url' => '/api/v1/shopping-test', 'verb' => 'POST'],
    ],
];
