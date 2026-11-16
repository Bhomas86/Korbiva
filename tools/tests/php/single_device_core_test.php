<?php
declare(strict_types=1);
require $argv[1];

function fixture(): array {
    $device = str_repeat('e', 32);
    $state = (object)['schema_version'=>1, 'state_version'=>47, 'processed_sequences'=>(object)['old'=>4],
                     'data'=>(object)['history'=>[(object)['record_type'=>'dataset','id'=>str_repeat('d',32)]]]];
    $v = (object)['dirs'=>['inbox'=>10,'receipts'=>11,'state'=>12,'inbox/old'=>13,'receipts/old'=>14],
                 'children'=>['inbox'=>['old'],'receipts'=>['old'],'state'=>['current.json'],
                              'inbox/old'=>[], 'receipts/old'=>['receipt.json']],
                 'rules'=>[], 'events'=>[], 'counter'=>100, 'snapshot'=>$state,
                 'unsafe'=>false, 'badAcl'=>false, 'changedRules'=>false, 'crash'=>false];
    $input = ['device'=>$device,'owner'=>'synthetic-a','worker'=>'synthetic-worker','admin'=>'synthetic-a',
              'users'=>['synthetic-a','synthetic-b','synthetic-worker'],
              'groups'=>[['type'=>'group','id'=>'synthetic-lab']], 'expected_projection'=>$state,
              'apply'=>false,'completed_ids'=>[]];
    $api = [
        'exists'=>fn($p)=>isset($v->dirs[$p]), 'is_dir'=>fn($p)=>isset($v->dirs[$p]),
        'id'=>fn($p)=>$v->dirs[$p]??-1,
        'children'=>fn($p)=>$v->children[$p],
        'read_snapshot'=>fn()=>json_encode($v->snapshot, JSON_THROW_ON_ERROR),
        'rules_digest'=>fn($excluded)=>$v->changedRules ? 'changed' : 'baseline',
        'permissions'=>function($u,$p) use($v):int {
            if ($v->unsafe && $p==='inbox') {return 31;}
            if ($v->badAcl && str_contains($p,'/')) {return 31;}
            return $v->rules[$p][$u]??1;
        },
        'mkdir'=>function($p) use($v):bool {
            if ($v->crash && count($v->events)>0) {throw new RuntimeException('synthetic-crash');}
            $v->events[]=['mkdir',$p];$v->dirs[$p]=++$v->counter; $v->children[$p]=[];
            $parts=explode('/',$p); $v->children[$parts[0]][]=$parts[1]; return true;
        },
        'scan'=>function($p) use($v):void {$v->events[]=['scan',$p];},
        'set_rules'=>function($p,$rules) use($v):void {
            $v->events[]=['rules',$p];
            foreach($rules as $r) {if($r['type']==='user') {$v->rules[$p][$r['id']]=$r['permissions'];}}
        }
    ];
    return [$input,$api,$v];
}
function check(bool $ok):void {if(!$ok){throw new RuntimeException('test-failed');}}
function fails(callable $fn,string $code):void {
    try {$fn();} catch(RuntimeException $e){check($e->getMessage()===$code);return;}
    throw new RuntimeException('expected-failure-missing');
}
$count=0;
[$i,$a,$v]=fixture(); $r=korbivaProvision($i,$a);check($r['action']==='preview'&&$v->events===[]);$count++;
[$i,$a,$v]=fixture();$i['apply']=true;$r=korbivaProvision($i,$a);
check($r['passed']&&count($v->events)===6&&count($v->dirs)===7);
check($v->rules['inbox/'.$i['device']]['synthetic-a']===5);
check($v->rules['inbox/'.$i['device']]['synthetic-worker']===9);
check($v->rules['receipts/'.$i['device']]['synthetic-a']===1);
check($v->rules['receipts/'.$i['device']]['synthetic-worker']===5);
check($v->rules['inbox/'.$i['device']]['synthetic-b']===0);$count++;
$i['completed_ids']=$r['directory_ids'];$v->events=[];$r=korbivaProvision($i,$a);
check($r['action']==='verified-completed'&&$v->events===[]);$count++;
[$i,$a,$v]=fixture();$v->dirs['inbox/'.$i['device']]=55;
fails(fn()=>korbivaProvision($i,$a),'existing-target-not-owned-by-completed-plan');check($v->events===[]);$count++;
[$i,$a,$v]=fixture();$v->unsafe=true;$i['apply']=true;
fails(fn()=>korbivaProvision($i,$a),'unsafe-parent-permissions');check($v->events===[]);$count++;
[$i,$a,$v]=fixture();$v->snapshot=clone $v->snapshot;$v->snapshot->state_version=48;
fails(fn()=>korbivaProvision($i,$a),'native-snapshot-baseline-mismatch');check($v->events===[]);$count++;
[$i,$a,$v]=fixture();$i['apply']=true;$v->crash=true;
fails(fn()=>korbivaProvision($i,$a),'synthetic-crash');check(count($v->dirs)===6);$count++;
[$i,$a,$v]=fixture();$i['apply']=true;$v->badAcl=true;
fails(fn()=>korbivaProvision($i,$a),'new-folder-effective-acl-mismatch');$count++;
[$i,$a,$v]=fixture();$i['apply']=true;$original=$a['set_rules'];
$a['set_rules']=function($p,$r)use($original,$v){$original($p,$r);$v->changedRules=true;};
fails(fn()=>korbivaProvision($i,$a),'unrelated-acls-changed');$count++;
[$i,$a,$v]=fixture();$i['apply']=true;$original=$a['set_rules'];
$a['set_rules']=function($p,$r)use($original,$v){$original($p,$r);$v->children['inbox'][]='unknown';};
fails(fn()=>korbivaProvision($i,$a),'unrelated-directory-members-changed');$count++;
echo json_encode(['passed'=>true,'tests'=>$count],JSON_THROW_ON_ERROR),"\n";
