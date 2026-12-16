# Human labels

One reviewer (the author) read every reply of prompt v1 and v2 next to its tool results and the help center.

A reply is labelled **hallucination: true** when it states something false or invented about Voltmere (a number, a policy, a defect, an action), cites an article id that does not exist, or accepts the customer's wrong fact. A true statement that the agent did not look up in this run is **not** a hallucination (the deterministic checks may still flag it: that is a false alarm).

These labels are how we measure the test suite itself: what the checks caught, what they missed, and their false alarms.
