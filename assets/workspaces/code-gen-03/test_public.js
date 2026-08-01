const {allocate}=require('./allocate');
if(JSON.stringify(allocate(10,[1,1,1]))!=='[4,3,3]') throw Error('bad');
