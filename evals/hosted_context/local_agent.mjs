// Fixed-action agent. Model text never enters a shell or the MCP arguments.
import {getLlama} from "node-llama-cpp";
import {execFileSync} from "node:child_process";

const llama = await getLlama({gpu: false, build: "never"});
const model = await llama.loadModel({modelPath: process.argv[2]});

async function generate(question, limit) {
    const context = await model.createContext({contextSize: 1024, threads: 2});
    try {
        const input = model.tokenize(`<|im_start|>user
${question}<|im_end|>
<|im_start|>assistant
<think>

</think>

`, true);
        const output = [];
        for await (const token of context.getSequence().evaluate(input, {temperature: 0, seed: 42})) {
            output.push(token);
            if (output.length === limit) break;
        }
        return {input: input.length, output: output.length, answer: model.detokenize(output).trim()};
    } finally {
        await context.dispose();
    }
}

const tasks = ["10:02:00", "10:09:00", "10:06:00", "10:05:10", "10:01:00", "10:05:00"];
for (const [i, time] of tasks.entries()) {
    for (const enabled of [Boolean(i % 2), !Boolean(i % 2)]) {
        const start = performance.now();
        const question = `At exactly ${time} UTC on 2026-10-09, what window title was observed?`;
        const tools = enabled ? "TRACE (read work history for 10:00 to 10:11 UTC)" : "none";
        const decision = await generate(`${question}
Available tools: ${tools}.
Choose one available tool to gather evidence, or SKIP if none is needed or available.
Reply only with the tool name or SKIP.`, 8);
        const called = enabled && decision.answer === "TRACE";
        const evidence = called ? JSON.parse(execFileSync(process.env.PYTHON || "python",
            ["-m", "evals.hosted_context.local_trace", process.argv[3]], {timeout: 30000})) : [];
        const result = await generate(`${question}
Copy the exact title and cite its event ID. Reply only as title | event_id
If no exact timestamp matches, reply only UNKNOWN.
Evidence rows (UTC time, title, event_id):
${JSON.stringify(evidence)}`, 48);
        console.log(JSON.stringify({time, enabled, decision, called, ids: evidence.map(row => row[2]),
            input: decision.input + result.input, output: decision.output + result.output,
            milliseconds: Math.round(performance.now() - start), cost_usd: null, answer: result.answer}));
    }
}
await model.dispose();
