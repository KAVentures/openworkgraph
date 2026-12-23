// Qwen3 non-thinking ChatML. Read only the disposable fixture projection on stdin.
import {getLlama} from "node-llama-cpp";
import {readFileSync} from "node:fs";

const trace = JSON.parse(readFileSync(0, "utf8"));
const llama = await getLlama({gpu: false, build: "never"});
const model = await llama.loadModel({modelPath: process.argv[2]});
const tasks = ["10:02:00", "10:09:00", "10:06:00", "10:05:10", "10:01:00", "10:05:00"];
for (const [i, time] of tasks.entries()) {
    for (const enabled of [Boolean(i % 2), !Boolean(i % 2)]) {
        const context = await model.createContext({contextSize: 1024, threads: 2});
        const sequence = context.getSequence();
        const evidence = enabled ? trace : [];
        const prompt = `<|im_start|>user
At exactly ${time} UTC on 2026-10-09, what window title was observed?
Copy the exact title and cite its event ID. Reply only as title | event_id
If no exact timestamp matches, reply only UNKNOWN.
Evidence rows (UTC time, title, event_id):
${JSON.stringify(evidence)}<|im_end|>
<|im_start|>assistant
<think>

</think>

`;
        const input = model.tokenize(prompt, true);
        const output = [];
        const start = performance.now();
        for await (const token of sequence.evaluate(input, {temperature: 0, seed: 42})) {
            output.push(token);
            if (output.length === 48) break;
        }
        console.log(JSON.stringify({time, enabled, input: input.length, output: output.length,
            milliseconds: Math.round(performance.now() - start), cost_usd: null,
            answer: model.detokenize(output).trim()}));
        await context.dispose();
    }
}
await model.dispose();
