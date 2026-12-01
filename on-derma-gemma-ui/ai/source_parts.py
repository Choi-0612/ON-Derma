"""Shared source passage selection for training and service requests."""
import re

from ai.tools import mentions_tool

TOOLS = ('손', '퍼프', '브러시')
PRODUCT = re.compile(r'프라이머|파운데이션|베이스|쿠션|컨실러|코렉터|파우더|픽서|세팅 스프레이|아이섀도우|아이섀도|섀도우|아이라이너|아이라인|마스카라|립스틱|립틴트|립밤|블러셔|하이라이터|쉐이딩|쉐딩|BB|CC', re.I)
ACTION = re.compile(r'바르|바를|바릅|발라|덧발|두드|눌러|누르|펴|도포|쓸|블렌딩|레이어링')
DETAIL = re.compile(r'얇|소량|조금|가볍|부드럽|경계|중앙|바깥|안쪽|바깥쪽|결을|국소|부분|부위|한 번|여러 번|남은 양|누르|두드|쓸')
# These passages do not establish application technique. Remove the passage, not the case.
UNSUPPORTED = re.compile(r'성분|추출물|비타민|판테놀|알란토인|히알루론|나이아신|티트리|병풀|살리실|레티놀|콜라겐|파라벤|알코올|실리콘|미네랄|치료|레이저|광전|경구|의약|항염|항균|항산화|재생|장벽|면역|혈관.{0,8}(?:개선|안정)|피지.{0,8}(?:억제|배출)|염증.{0,8}(?:완화|감소|예방)|논문|연구|SPF|PA\+|염증|예방|질환|피부염|자극.{0,5}없|홍조.{0,10}완화|붉은\s*기.{0,10}완화|doi|https?://', re.I)
ORPHAN = re.compile(r'^(?:이는|이를|이러한|이렇게|이 성분|해당 성분|그 효과)')
CHOICES = {'손': r'손(?:끝|가락)?', '퍼프': r'(?:퍼프|스펀지|스폰지)', '브러시': r'(?:브러시|브러쉬|붓)'}
PERSONAL = re.compile(r'\d{2}대|남성|여성|거주|피부\s*톤(?:은|이)|흰\s*피부|갈색\s*피부')
REMOVAL = re.compile(r'클렌징|클렌저|리무버|걷어내|메이크업(?:을|은)?\s*(?:지우|제거)')


def clean_question(text):
    return ' '.join(part.strip() for part in re.split(r'(?<=[.!?。])\s+|\n', text)
                    if part.strip() and not PERSONAL.search(part))


def requested_products(question):
    return set(match.casefold() for match in PRODUCT.findall(question))


def relevant_method(text, question):
    point = r'블러셔|립스틱|립틴트|립밤|입술|눈썹|눈꺼풀|속눈썹|아이섀도우|아이섀도|섀도우|아이라이너|아이라인|마스카라|하이라이터|쉐이딩|쉐딩'
    if re.search(point + r'|음영|눈\s*화장', question):
        return True
    base_problem = re.search(r'들떠|들뜨|들뜸|건조|번들|유분|무너|가리|커버|색소', question)
    return not (base_problem and re.search(point, text))


def cover_action(text):
    return bool(re.search(r'(?:컨실러|코렉터)(?:를|는|로)\s*', text) and ACTION.search(text))


def method_score(text, question):
    products = requested_products(question)
    score = 10 * len(products.intersection(requested_products(text)))
    if re.search(r'가리|커버|색소', question) and cover_action(text):
        score += 4
    for trigger, relevant in ((r'들떠|들뜨|들뜸|건조', r'얇|밀착|적신|수분'),
                              (r'번들|유분|무너', r'파우더|픽서|유분|수정'),
                              (r'가리|커버|색소', r'컨실러|코렉|경계|국소')):
        if re.search(trigger, question) and re.search(relevant, text):
            score += 2
    return score


def rewrite_method(text):
    # Small grammatical rewrites preserve the action; no new cosmetic claim is added.
    for old, new in (('바르는 것이 좋습니다', '발라주세요'), ('바르는 것이 바람직합니다', '발라주세요'),
                     ('바릅니다', '발라주세요'), ('도포합니다', '발라주세요'),
                     ('밀착시킵니다', '밀착시켜주세요'), ('블렌딩합니다', '블렌딩해주세요')):
        text = text.replace(old, new)
    return text


def method_title(text):
    """Display labels come from the method, rather than a second model guess."""
    names = []
    for match in PRODUCT.finditer(text):
        if re.match(r'\s*(?:프리|(?:을|를)?\s*사용\s*전)', text[match.end():]):
            continue
        if match.group() not in names:
            names.append(match.group())
    return '·'.join(names[:3]) + ' 사용' if names else '도포와 경계 정리'


def fragments(answer, rejected):
    kept = []
    for match in re.finditer(r'[^.!?。\n;]+[.!?。;]?', answer):
        text = match.group().strip()
        if not text:
            continue
        text = re.sub(r'피부\s*증상\s*개선용\s*', '', text)
        text = re.sub(r'주면[^.!?。;]*(?:하루\s*종일|완벽)[^.!?。;]*', '주세요', text)
        if REMOVAL.search(text):
            rejected['removal_instruction'] += 1
            continue
        product = PRODUCT.search(text)
        if re.search(r'세안|물기', text) and (not product or not ACTION.search(text[product.end():])):
            rejected['preparation_without_application'] += 1
            continue
        if PERSONAL.search(text):
            # Retain an application clause after a personal preamble when separable.
            clauses = re.split(r',\s*|(?:경우|있다면|계신다면|고려할 때|고민이라면),?\s*', text)
            text = ', '.join(clause for clause in clauses if not PERSONAL.search(clause)).strip()
            if not text:
                rejected['demographic_passage'] += 1
                continue
        # A safe application clause can precede an unrelated ingredient claim in one sentence.
        unsafe = UNSUPPORTED.search(text)
        if unsafe:
            boundaries = list(re.finditer(r',|(?:또한|추천 성분|권장 성분)', text[:unsafe.start()]))
            if boundaries:
                prefix = text[:boundaries[-1].start()].strip(' ,')
                if ACTION.search(prefix) and DETAIL.search(prefix) and not UNSUPPORTED.search(prefix) and not PERSONAL.search(prefix):
                    kept.append(prefix)
                    rejected['unsafe_tail_removed'] += 1
            rejected['unsupported_passage'] += 1
            continue
        if re.search(r'크림|토너|에센스|앰플|세안|선크림|스킨케어', text) and not PRODUCT.search(text):
            rejected['skincare_only_passage'] += 1
            continue
        if ORPHAN.search(text):
            rejected['orphan_context'] += 1
        elif ACTION.search(text) and DETAIL.search(text) and (PRODUCT.search(text) or any(mentions_tool(text, tool) for tool in TOOLS)):
            kept.append(text)
        else:
            rejected['not_application_instruction'] += 1
    return kept


def selected_method(text, tools):
    # Resolve explicit alternatives without inventing a new action ("손끝이나 퍼프로").
    for omitted in TOOLS:
        if omitted in tools:
            continue
        for chosen in tools:
            text = re.sub(CHOICES[omitted] + r'(?:이나|나|또는)\s*(' + CHOICES[chosen] + r')', r'\1', text)
            text = re.sub('(' + CHOICES[chosen] + r')(?:이나|나|또는)\s*' + CHOICES[omitted], r'\1', text)
    if any(mentions_tool(text, tool) for tool in TOOLS if tool not in tools):
        return None
    return re.sub(r'[*#`]', '', text).strip()

