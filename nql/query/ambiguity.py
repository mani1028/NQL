from typing import List, Dict, Any, Optional, Tuple

class ClarificationOption:
    def __init__(self, id: str, label: str, context: str):
        self.id = id
        self.label = label
        self.context = context
        
    def to_dict(self):
        return {"id": self.id, "label": self.label, "context": self.context}

class AmbiguityClarifier:
    """
    Handles cases where multiple valid paths, columns, or tables exist
    with similar confidence scores.
    """
    
    def check_ambiguity(self, candidates: List[Tuple[str, float]], threshold: float = 0.05) -> Optional[List[ClarificationOption]]:
        """
        Given a ranked list of candidates [(name, score)], check if the top candidates
        are too close in score (ambiguous).
        """
        if not candidates or len(candidates) < 2:
            return None
            
        top_score = candidates[0][1]
        second_score = candidates[1][1]
        
        # If the difference between the top two is within the threshold, we have ambiguity
        if (top_score - second_score) <= threshold:
            options = []
            for i, (cand, score) in enumerate(candidates):
                # Include all candidates that are close to the top score
                if (top_score - score) <= threshold:
                    options.append(ClarificationOption(
                        id=cand,
                        label=cand.replace('_', ' ').title(),
                        context=f"Match score: {score:.2f}"
                    ))
            return options
            
        return None
        
    def generate_clarification_response(self, question: str, options: List[ClarificationOption]) -> Dict[str, Any]:
        """
        Generates a structured response to be returned to the frontend.
        """
        msg = "I found multiple possibilities. Which one did you mean?"
        return {
            "type": "clarification",
            "message": msg,
            "options": [opt.to_dict() for opt in options]
        }
