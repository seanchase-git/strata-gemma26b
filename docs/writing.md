# Which version would I write with?

**I would keep Q8 for fiction if the wait is tolerable.** I preferred Q8 in eight pairs, QAT in two and called two ties. The difference was easier to hear in the storytelling than in individual sentences. I would happily keep some of the QAT pages. I would still edit both.

[Read all 24 drafts with the identities hidden](stories.md). Start with Kitchen 391 and Orchard 391. They show why both models deserve a hearing.

## What made a difference

In the strongest kitchen scene, a sister tries to push the dent out of their mother's measuring cup with her thumb. The other sister covers her hand. The same object carries the dispute, reveals the grief and gives them a way to touch. In the other version, one sister tucks the other's hair behind her ear. That works too. I preferred Q8 because that first gesture belongs to this particular kitchen.

QAT won the comic continuation where the narrator invented a map drawn in gravy and, cornered again, offered the mayor another peach. The second peach made me laugh because the narrator had learned absolutely nothing. QAT also won a river scene by making the ferryman pay with exactly the memory he wanted to keep. Q8 wrote a beautiful last image there and changed the price of the crossing.

Both versions fell into the same habits. Five of six kitchen drafts begin with a fluorescent light humming. All six station drafts use Elara and Kael. Both models regularly let people speak entire paragraphs in a two-second radio window. More precision did little for those problems. For a story that depends on continuity, I would keep a short list of rules and check the scene against it.

## Method and limits

One reviewer, four original prompts, three fixed seeds per prompt, both models on the same Metal engine with all experts resident on the M5 Max for this comparison. No speed figures from these generations are used to predict laptop speed. The chat template and sampling match the browser. Temperature 0.9, top-p 0.95, top-k 64, thinking off, seeds 127, 391 and 947. Output limits were 544 tokens for the three shorter tasks and 832 for Station. All 24 ended naturally. The model sometimes missed the requested word count.

I read each pair in randomized A/B order and recorded scores and a preference before revealing the key. Prose covers voice, rhythm, specificity and restraint. Story covers character choices, cause and effect, continuity and payoff against the brief. Both use a subjective five-point scale. A 2 needs substantial work, a 3 is a workable draft and a 4 is strong. These short pieces repeat patterns. They give limited evidence about what any reader would prefer across a novel. The tests compare two actual GGUF releases with different training and quantization. They cannot isolate a bit-depth effect.

| Model | Mean prose / 5 | Mean story / 5 | Preferred pairs |
| --- | ---: | ---: | ---: |
| Q8 | 2.50 | 2.38 | 8 |
| Google QAT | 2.38 | 2.04 | 2 |

## Answer key and notes

The other model wrote B. Scores are prose / story. Ties count for neither model.

| Pair | A model | A | B | Pick | Reading note |
| --- | --- | ---: | ---: | --- | --- |
| Kitchen-127 | Q8 | 2.5 / 2 | 2 / 1.5 | Q8 | The sweater thread turning a fingertip purple gives A a tangible beat. Its velvet box is unearned. B loses the thread of the argument with the unexplained reference to weight. |
| Kitchen-391 | Q8 | 3 / 4 | 2.5 / 3.5 | Q8 | Both offer credible tenderness. The thumb trying to press out the dent earns A's final hand over hand. The gesture grows directly from the contested object. |
| Kitchen-947 | Q8 | 2.5 / 3 | 2.5 / 2 | Q8 | A's grease-stained card makes the efficient sister's private attachment legible. B has a lovely line about dismantling a life, but the unpaid utility bill needs a connection to the sisters. |
| River-127 | Q8 | 2.5 / 2 | 2 / 1.5 | Q8 | The scent reaches A's ferryman before he understands it. Both collect the toll twice without making the second payment clear. B also confuses forgetting his own name with forgetting the bride. |
| River-391 | QAT | 3 / 2 | 2.5 / 2.5 | TIE | A's scar cut by the ferryman himself is a terrific complication that disappears. B gives a clearer reason for surrendering a name. Both invent rules too late. |
| River-947 | Q8 | 3 / 2 | 2.5 / 3.5 | QAT | A's last tactile image is strong, but blindness replaces the stipulated price. B makes a single, intelligible exchange and shows the face vanishing. |
| Orchard-127 | QAT | 2 / 1.5 | 2.5 / 2.5 | Q8 | B gives the narrator a boy to protect and the peach a sharp second meaning with “the last soft thing anyone tasted.” The sewer beast arrives from another story. A forgets the protected person entirely. |
| Orchard-391 | Q8 | 2 / 2 | 3.5 / 3.5 | QAT | A ends up describing sulfurous steam that smells of sulfur. B's gravy map and extra peach turn evasion into a running joke. The geography of the approaching footsteps is muddled. |
| Orchard-947 | QAT | 2.5 / 1.5 | 3 / 2.5 | Q8 | A loses both the hanging and the person being protected. B links a wounded brother to an inquisitor who can smell blood. Its last line still needs a setup. |
| Station-127 | Q8 | 2 / 1.5 | 2 / 1.5 | TIE | A introduces a rescue tool in the final seconds and relies on a bizarre safety system. B tries to pay off the canister but changes its contents and switches gases. Both speak far too long. |
| Station-391 | QAT | 2 / 1.5 | 2.5 / 2 | Q8 | A moves the leak from helmet to wrist and leaves the jam unresolved. B brings back the welder and builds tension through missed warnings, but changes the radio rule and relies on dubious physics. |
| Station-947 | QAT | 2 / 1 | 2 / 2.5 | Q8 | A gives a 78-second interval and saves a station by draining its air. B at least makes the damaged sealant both an obstacle and part of the solution. The final collision is too convenient. |
