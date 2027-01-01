# Private stores: an agent's records leave the project

Design of unbuilt work. Each point names what it rests on: P is a ruling of person:ryzhakar of 2026-12-28 (the journal of that day, 21:33 to 21:46), T is what thirteen members found in their own records (same journal, 21:38 to 21:41), S is this project's own choice, with its closest alternative.

## Who has what

1. The project keeps what a stranger who clones it needs: goals, rules, facts, specs, the change log. An agent keeps its journal, its session notes and its drafts in a private store, never in the project's repository. (P)
2. Agents have a store; people have none. (P)
3. A store is one private git repository for each agent, over all its projects. It holds the agent's own part, which goes with it everywhere, and one folder for each project. (S; alternative: one store for each agent and project)
4. The project's folder in the store holds the running notes on the job: in hand, waiting, handed out, owed. Whoever takes the job over is given that folder. An employer's folder can stay behind when the agent moves. (S; alternative: a private folder beside the project, which stays there for whoever holds the job)

## Who decides on the form

5. memento sets the form of a store and the agent may add to it. The project has no say: in eight projects nobody had shaped the journal, but for two event kinds in one. (T, S; alternative: each project, as today)
6. The society or the person sets where the stores lie. memento takes any path, from a file `.memento-store` in the checkout, which git ignores, or from the environment. The project never names an agent or a store. (T, S)

## How the line is drawn

7. A project's config lists the project's kinds of record. If it lists journal kinds, they are written into the project, as today; if it lists none, they go to the store, and memento refuses them in the project. No project changes until it takes the journal kinds out. (S; alternative: a new key naming what is private)
8. A single line is sorted as it is written, by one question: does somebody who joins the project tomorrow need it, to use the thing or to change it rightly? Only then does it belong to the project; in doubt it stays the agent's. Goals, rules, facts, plans and the change log are each split by that question. (P, 2027-01-01, heard by newcomers--identity)
8a. A rule moves either way: `memento directive share` makes an agent's rule the project's, written anew, and `memento directive keep` takes back one that binds a single agent. (P, the same day)
9. What an agent learns and a newcomer needs goes into the project. Closing a stretch of work asks for it. (T)
10. A rule, a spec or a change carries the decision, the person's handle and the date, and quotes nobody. (P) Checking a person's words is the society's matter; a ground can name the address that the society gives them. (P)

## What memento then does

11. The start report reads the last close from the store and compares the commit it names with the project as it stands now.
12. `memento commit` commits journal files in the store's repository and project records in the project's.
13. A second copy of a store is worth having, or it is lost with its machine. memento says that, and prescribes neither that there is one nor where; the start report names a store without a remote in three words. (P, 2027-01-01, heard by newcomers--identity)

## What it costs

14. Old journals stay where they are; nothing is moved out of a public history by this.
15. `plugin/ONTOLOGY.md` defines a principal by one project's charter and records, and a scope as one project with one operator. Both changed on the ruling of 2027-01-01: an agent is larger than a project.

## Order

First the tool finds a store and writes there. Then the close asks for what belongs to the project. Then the skills and the ontology. This project's steward moves its own journal first; other members follow when they choose.
