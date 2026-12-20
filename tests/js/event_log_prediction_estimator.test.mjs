import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const scope={window:{},document:{}};
vm.runInNewContext(fs.readFileSync(new URL('../../dashboard/event_log_predictions.js',import.meta.url),'utf8'),scope);
const {predictionSpec}=scope.window.__owgEventLogPredictionModel;

test('the censoring-aware estimator is opt-in and validated',()=>{
  assert.equal(predictionSpec({ends:['Close']}).estimator,undefined);
  assert.equal(predictionSpec({ends:['Close'],estimator:'completed_cases'}).estimator,undefined);
  assert.equal(predictionSpec({ends:['Close','Cancel'],estimator:'survival'}).estimator,'survival');
  assert.throws(()=>predictionSpec({ends:['Close'],estimator:'neural'}),/what to learn from/);
});

test('prediction completion labels retain exact punctuation and whitespace',()=>{
  const spec=predictionSpec({ends:['Close, archived',' Cancel '],estimator:'survival'});
  assert.deepEqual(Array.from(spec.end_activities),['Close, archived',' Cancel ']);
  assert.throws(()=>predictionSpec({ends:'Close, Cancel'}),/activities that end a case/);
  assert.throws(()=>predictionSpec({ends:[]}),/activities that end a case/);
});
