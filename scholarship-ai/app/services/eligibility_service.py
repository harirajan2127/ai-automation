from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from app.models.database import Scholarship, Student, EligibilityCheck
from app.schemas.scholarship import StudentCreate, EligibilityScholar
import json

class EligibilityService:
    def __init__(self, db: Session):
        self.db = db
    
    def check_eligibility(
        self, 
        student_data: StudentCreate,
        scholarship_ids: Optional[List[int]] = None
    ) -> List[EligibilityScholar]:
        """Check which scholarships a student is eligible for"""
        
        # Get scholarships to check
        query = self.db.query(Scholarship).filter(Scholarship.is_active == True)
        if scholarship_ids:
            query = query.filter(Scholarship.id.in_(scholarship_ids))
        scholarships = query.all()
        
        eligible = []
        
        for scholarship in scholarships:
            score, reasons = self._evaluate_scholarship(scholarship, student_data)
            
            if score >= 50:  # 50% threshold for eligibility
                eligible.append(EligibilityScholar(
                    scholarship_id=scholarship.id,
                    scholarship_name=scholarship.name,
                    eligibility_score=score,
                    reasons=reasons
                ))
        
        # Sort by eligibility score
        eligible.sort(key=lambda x: x.eligibility_score, reverse=True)
        return eligible
    
    def _evaluate_scholarship(
        self, 
        scholarship: Scholarship, 
        student: StudentCreate
    ) -> tuple[float, List[str]]:
        """Evaluate a single scholarship for a student"""
        score = 0.0
        reasons = []
        total_criteria = 0
        
        criteria = scholarship.eligibility_criteria or {}
        
        # Check GPA requirement
        if "min_gpa" in criteria:
            total_criteria += 1
            min_gpa = float(criteria["min_gpa"])
            if student.gpa and student.gpa >= min_gpa:
                score += 25
                reasons.append(f"✓ GPA {student.gpa} meets minimum {min_gpa}")
            else:
                reasons.append(f"✗ GPA requirement: minimum {min_gpa} (your GPA: {student.gpa or 'not provided'})")
        
        # Check category requirement
        if "category" in criteria:
            total_criteria += 1
            allowed_categories = [c.lower() for c in criteria["category"]]
            if student.category and student.category.lower() in allowed_categories:
                score += 25
                reasons.append(f"✓ Category '{student.category}' is eligible")
            else:
                reasons.append(f"✗ Category must be one of: {criteria['category']}")
        
        # Check family income
        if "max_income" in criteria:
            total_criteria += 1
            max_income = float(criteria["max_income"])
            if student.family_income and student.family_income <= max_income:
                score += 25
                reasons.append(f"✓ Family income {student.family_income} is within limit {max_income}")
            else:
                reasons.append(f"✗ Income must be below {max_income} (your income: {student.family_income or 'not provided'})")
        
        # Check year of study
        if "eligible_years" in criteria:
            total_criteria += 1
            eligible_years = criteria["eligible_years"]
            if student.year and student.year in eligible_years:
                score += 25
                reasons.append(f"✓ Year {student.year} is eligible")
            else:
                reasons.append(f"✗ Only years {eligible_years} are eligible (your year: {student.year})")
        
        # Calculate percentage score
        if total_criteria > 0:
            score = (score / (total_criteria * 25)) * 100
        else:
            score = 100  # No specific criteria, assume eligible
        
        return score, reasons
    
    def save_eligibility_check(
        self,
        student_id: int,
        eligible_scholarships: List[EligibilityScholar],
        student_data: Dict
    ) -> EligibilityCheck:
        """Save an eligibility check result"""
        check = EligibilityCheck(
            student_id=student_id,
            eligible_scholarships=[s.dict() for s in eligible_scholarships],
            check_data=student_data,
            result_summary=f"Found {len(eligible_scholarships)} eligible scholarships"
        )
        self.db.add(check)
        self.db.commit()
        self.db.refresh(check)
        return check
