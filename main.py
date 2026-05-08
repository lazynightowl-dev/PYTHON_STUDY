import json
import math
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List

# 1. 데이터 로드
try:
    with open('final_data.json', 'r', encoding='utf-8') as f:
        raw_data = json.load(f)
except FileNotFoundError:
    raw_data = []

course_dict = {}
for item in raw_data:
    subject = item["subject"]
    if subject not in course_dict:
        course_dict[subject] = []
    course_dict[subject].append(item)

# 2. FastAPI 서버 및 입력 데이터 규격
app = FastAPI()

class ScheduleRequest(BaseModel):
    courses: List[str]  
    w1: float = 10.0    # 공강 
    w2: float = 2.0     # 이동거리 
    w3: float = 5.0     # 1교시 


# 3. 공강 + 동선 + 1교시 스코어링
def calculate_score(schedule, w1, w2, w3):
    total_distance = 0
    morning_classes = 0
    total_gaps = 0
    
    # 1. 사이버 강의를 제외한 오프라인 수업의 시간과 좌표를 딕셔너리로 매핑
    time_to_location = {}
    
    # 2. 요일별(0~5) 교시(1~14) 리스트
    daily_times = {i: [] for i in range(6)} 
    
    for cls in schedule:
        if any(t % 15 <= 2 for t in cls['times']):
            morning_classes += 1
            
        if not cls['is_cyber']:
            loc = cls.get('location', [{'lat': 0, 'lng': 0}])[0]
            for t in cls['times']:
                day_idx = t // 15
                period = t % 15
                
                if day_idx in daily_times:
                    daily_times[day_idx].append(period)
                    time_to_location[t] = loc

    # 3. 요일별 공강 및 연속 수업 동선 계산
    for day in range(6):
        if not daily_times[day]:
            continue
            
        periods = sorted(daily_times[day])
        
        for i in range(len(periods) - 1):
            gap = periods[i+1] - periods[i] - 1
            
            if gap > 0:
                total_gaps += gap
                
            elif gap == 0:
                t1 = (day * 15) + periods[i]
                t2 = (day * 15) + periods[i+1]
                
                loc1 = time_to_location.get(t1)
                loc2 = time_to_location.get(t2)
                
                if loc1 and loc2 and loc1['lat'] != 0 and loc2['lat'] != 0:
                    dist = math.sqrt((loc1['lat'] - loc2['lat'])**2 + (loc1['lng'] - loc2['lng'])**2) * 111000
                    total_distance += dist

    # 4. 최종 점수 (기본 10000점에서 패널티를 깎는 방식)
    score = 10000 - (w1 * total_gaps * 50) - (w2 * total_distance) - (w3 * morning_classes * 100)
    return score


# 4. 백트래킹 (조합 생성 API)
@app.post("/api/schedule")
def generate_schedule(req: ScheduleRequest):
    desired_courses = req.courses
    
    if not desired_courses:
        raise HTTPException(status_code=400, detail="선택된 과목이 없습니다.")
        
    valid_schedules = []
    
    def backtrack(course_idx, current_schedule, current_times):
        if course_idx == len(desired_courses):
            valid_schedules.append({
                "schedule": list(current_schedule),
                "score": calculate_score(current_schedule, req.w1, req.w2, req.w3)
            })
            return

        subject = desired_courses[course_idx]
        
        if subject not in course_dict:
            return

        for section in course_dict[subject]:
            sec_times = set(section['times'])
            
            if section['is_cyber'] or sec_times.isdisjoint(current_times):
                current_schedule.append(section)
                new_times = current_times.union(sec_times) if not section['is_cyber'] else current_times
                
                backtrack(course_idx + 1, current_schedule, new_times)
                current_schedule.pop()

    backtrack(0, [], set())
    
    if not valid_schedules:
        raise HTTPException(status_code=404, detail="선택하신 과목들의 시간이 모두 겹쳐서 시간표를 생성할 수 없습니다.")
        
    # 점수 높은 순 정렬 후 상위 10개만 리턴
    valid_schedules.sort(key=lambda x: x['score'], reverse=True)
    
    return {
        "status": "success",
        "total_cases": len(valid_schedules),
        "data": valid_schedules[:10] 
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
