<?php
declare(strict_types=1);

return [
    'ocs' => [
        ['name' => 'pilot#version', 'url' => '/api/v1/version', 'verb' => 'GET'],
        ['name' => 'pilot#snapshot', 'url' => '/api/v1/list', 'verb' => 'GET'],
        ['name' => 'pilot#batch', 'url' => '/api/v1/checks', 'verb' => 'POST'],
    ],
];
