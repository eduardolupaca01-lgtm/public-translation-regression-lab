"""WOLF. Lectura estructural completa antes de producir una copia con textos localizados."""
import collections,struct,re,unicodedata,hashlib

def require(ok,code):
    if not ok:raise ValueError(code)
class Reader:
    def __init__(self,b):self.b=b;self.p=0
    def take(self,n):
        require(0<=n<=len(self.b)-self.p,'TRUNCADO')
        self.p+=n
        return self.b[self.p-n:self.p]
    def u(self):return int.from_bytes(self.take(4),'little')
    def count(self,lim):
        n=self.u();require(n<=lim,'CONTEO');return n
    def one(self):return self.take(1)[0]
    def expect(self,b):require(self.take(len(b))==b,'ESTRUCTURA')
    def string(self):
        raw=self.take(self.count(1024*1024))
        require(raw[-1:]==b'\0' and b'\0' not in raw[:-1],'CADENA')
        return raw[:-1]
    def strings(self):
        for _ in range(self.count(4096)):self.string()

def metadata_string(reader,review,category):
    """Count structurally parsed metadata without treating it as display text."""
    raw=reader.string()
    if isinstance(review,Slots):
        review.metadata_fields[category]+=1
        review.metadata_fields['empty' if not raw else 'nonempty']+=1
    return raw

def metadata_strings(reader,review,category):
    for _ in range(reader.count(4096)):metadata_string(reader,review,category)

def probable_display_text(value):
    # Diagnostic only: human-like text outside a verified presentation slot.
    # Exclude common paths, controls, identifiers and code-like delimiters.
    if not 5<=len(value)<=1200 or re.search(r'[\\/{}<>=$@|_\x00]',value):return False
    if re.search(r'[ぁ-ヿ一-鿿]',value):return len(value)>=8 and bool(re.search(r'[。！？、…\s]',value))
    return len(re.findall(r"[A-Za-zÀ-ÿ]{2,}",value))>=3

def inventory_field(review,start,raw,encoding):
    # Structural inventory only, including short strings, paths and empty
    # fields. No text retained, no inference of presentation eligibility.
    if not isinstance(review,Slots):return
    review.field_count+=1
    if len(review.field_inventory)>=200000:
        review.inventory_limited=True
        return
    try:value=raw.decode(encoding)
    except UnicodeError:kind='decode_error'
    else:
        kind='empty' if not value.strip() else 'probable' if probable_display_text(value) else 'other'
    review.field_inventory[start]=kind

def audit_candidate_kind(value):
    """Metadata-only evidence, not authorization to localize a field.
    Short labels and formatted strings are otherwise invisible to the
    conservative three-word prose heuristic. Keep paths/IDs out where possible.
    """
    if probable_display_text(value):return 'prose'
    if not 2<=len(value)<=1200:return None
    if re.search(r'(?i)\.(?:png|jpe?g|bmp|wav|ogg|mp3|dat|mps|txt|csv|exe|dll)\s*$',value):return None
    if ESCAPE.search(value):
        visible=ESCAPE.sub('',value).strip()
        if (not re.search(r'[\\/{}<>=$@|_\x00]',visible)
                and (re.search(r'[ぁ-ヿ一-鿿]',visible) or
                     re.search(r'[A-Za-zÀ-ÿ]{2,}',visible))):
            return 'formatted'
        return None
    value=value.strip()
    if re.fullmatch(r"[A-Za-zÀ-ÿぁ-ヿ一-鿿][A-Za-zÀ-ÿぁ-ヿ一-鿿 '’–-]{1,49}",value):
        return 'short'
    return None

def audit_field(review,start,kind,raw,encoding):
    if not isinstance(review,Slots):return
    try:value=raw.decode(encoding)
    except UnicodeError:return
    candidate=audit_candidate_kind(value)
    if candidate:
        if len(review.audit_fields)<100000:
            review.audit_fields[start]=kind if candidate=='prose' else (candidate,*kind)
        else:review.audit_limited=True

# Two inspected common-event menu renderers. Fingerprints include every
# numeric operand, opcode, indent, field count and route/extra shape, but no
# text; thus re-reading a localized copy has the same contract.
MENU_SHAPES={
    '19ffa93979fc0dcd505530cd631ca0021537fb3840e2e34df433506452a01ebf',
    '018e7c5947099797f208425bb58d1dcbdc366559e675de356938ba7fe892040f',
}
def bound_menu_groups(rows,encoding):
    # Literal values flowing only into a local display variable, text-picture
    # or choice and literal comparison. Any unknown use disables that variable.
    result=[]
    for index in range(5,9):
        variable=1600000+index
        assign=[];compare=[];display=False;invalid=False
        for op,args,indent,fields,route,extra in rows:
            if variable in args:
                if op==122 and args in ((variable,0),(variable,0,0)) and len(fields)==1 and route==0:
                    assign+=fields
                elif op==112 and args in ((17,variable),(2,variable,variable)) and len(fields)==4 and route==0:
                    if args[0]==17 and any(raw for _,_,raw in fields[1:]) or args[0]==2 and any(raw for _,_,raw in fields[2:]):invalid=True
                    compare+=fields[:1 if args[0]==17 else 2]
                else:invalid=True
            for start,end,raw in fields:
                try:value=raw.decode(encoding)
                except UnicodeError:invalid=True;continue
                token=r'\cself['+str(index)+']'
                if token not in value:continue
                if (op==102 and value==token or op==150 and len(args)>=11 and args[0]&255==32 and value==r'\f[20]'+token):
                    display=True
                else:invalid=True
        if invalid or not display or not assign:continue
        values={raw for _,_,raw in assign}
        if any(raw not in values for _,_,raw in compare if raw):continue
        # Empty constants stay invariant, as do all unselected fields.
        members=sorted({(a,b,raw.decode(encoding)) for a,b,raw in assign+compare if raw})
        if members:result.append((index,members))
    return result

VISUAL_LOCAL_SHAPES={
    # Independently inspected, local display-only assignment groups.
    'dd0257b1d6ab3778d4faa5eda966ac79912db8d5db6a151a91c33b143b6bdc2a',
    '7e428e4af6a7511d9d8e03b72934d2ede3b5c0dc4d32e943b877b42e0fac1f5f',
    '88de6f9ed4d45c15289ae4cf91e1a892fcdf30bd5fe5280d5d33932d8cb790bd',
    '018e7c5947099797f208425bb58d1dcbdc366559e675de356938ba7fe892040f',
    '06c7b56f4927b8bd20a2cc529244fadfe67325b035a4b4bb5a74d10c9a1c4fa6',
    '0bdec5c891885defe9de9619f43a9d41da3d18c752f1e78d3c396c3793feb137',
    '0e1a098e59e8d44a0418f810906678c1f8f5d5ebd6098ead2361921c3c0e2013',
    '19ffa93979fc0dcd505530cd631ca0021537fb3840e2e34df433506452a01ebf',
    '309fab4e1e3c1680adbd30109ba1a1ef049af0985bcfca11796e084693f9efde',
    '37c3eeddf1d0e36c07248312239cdb394b8e397a155692674c3eb7b8defc7b2c',
    '47f4b906dcade85c96f53dc50307013c9e64154377f080b65800abcb3d4582cd',
    '51cdd916a68db835cd3b36ea265ab7aff0d3413e4da15e6254fbb9bb602cdca1',
    '52f9e9972f055fa2409e7cea741aace28d571646bd40e03b71b0f7e1d982a7fb',
    '564c77fb28330b12158633aa16adeadd715f239e493a2c2e858ea5482da71c94',
    '66aed0143f87f80a1c55ecbca2ac48bdd63cc35565f4644a2637d08158aead5e',
    '6997d7127f13d95c40ff90abc26772ae3d2caf65c4e0eda5e10775a6bc722246',
    '6c02ba77bcddd607582b86c260b37104fbd32727fd28c073c6e702027ac61f02',
    '773c44fe23a253ec4bea1513d18bbf8549316dced2e557929294403dd2238934',
    '78b3719232682c4ba870f289de25b6e01b541b9e5a458eaf4ab1a6fcdb53e13a',
    '8a523e8261e768bd53edea5f75bd84d4cae49732ab6054a1697b596d03f774e0',
    '900777b3683627573df285758ff994b244eb1c24bba4b7575c614b25092d0be5',
    '912007b85007b36b18fbf16b0140bf9a087c6a2d7a9c7ce6248694a66f996ebe',
    '96e3a4b9169e813e0efc9ecd4ea4a00349ae96df339dd9974075c2d869a5a382',
    '9c5ff787253c9ead381a85aefacd5769b87365dddf4e2149db19f92f242988a5',
    '9c74e57b446d3c6ec0d68ed1e359d9a06c8e57ebde3a4e77c63286af76c6b999',
    'b6715a5219ae808d2b9fdaf71b50ae72bafbe446b78b070beb23814e1ef94712',
    'c14b11615aeb12e3f9d45dcf72970cf079dfd8f88814d45b4ef90c2bfe93a00f',
    'cb9c7897c48cd9cc12e1edcc2308928c9558c850b6273b43b1896d51e760c43a',
    'd10839c6d3842674a1545e9813cffced79fc1afad0bc47056f0a982fc84fd52d',
    'de51206706aa275396a69b7b52fd6f1c793acffa3e2fe18ca32692b706eee323',
    'dfad73d068fd40904f37e0e9bb57fc76fb7482d36b63cbcd2c75fd9624178486',
    'efbf4c664ebbca20244461b45913f68dcafd7fc001c3e31db69c331168ba3f72',
    'f0b217159476d90fd206df692d7901a9c583f2e26ad811e617ccfa78a9b04550',
    'f736945b46361cea3e5e8b5eda3c5482334c650635d46522646216550d6b414f',
}

def visible_local_assignments(rows,encoding):
    """Closed, read-only presentation flow within a single common event.
    A literal local string is eligible only when all statically observed
    uses are direct display operands. Unknown use or comparison blocks it.
    """
    result=[]
    candidates={args[0] for op,args,_,fields,route,_ in rows
                if op==122 and args and 1600000<=args[0]<1600100 and route==0 and len(fields)==1}
    for variable in candidates:
        idx=variable-1600000;token=r'\cself['+str(idx)+']'
        direct=re.compile(r'\\cself\[0*'+str(idx)+r'\]',re.I)
        assign=[];render=set();invalid=False
        for op,args,indent,fields,route,extra in rows:
            if variable in args:
                if op==122 and args in ((variable,0),(variable,0,0)) and len(fields)==1 and route==0:
                    assign+=fields
                else:invalid=True;break
            for start,end,raw in fields:
                try:value=raw.decode(encoding)
                except UnicodeError:invalid=True;break
                if not direct.search(value):continue
                tokens=[m.group() for m in ESCAPE.finditer(value) if direct.search(m.group())]
                if not tokens or any(t.casefold()!=token for t in tokens):invalid=True;break
                if op==101 and len(fields)==1:render.add('dialogue')
                elif op==102:render.add('choice')
                elif op==150 and len(args)>=11 and args[0]&255==32 and len(fields)==1:render.add('picture')
                else:invalid=True;break
            if invalid:break
        if invalid or not render or not assign or 'dialogue' in render and 'choice' in render:continue
        role='dialogue' if 'dialogue' in render else 'choice' if 'choice' in render else 'picture'
        # Empty values are intentional. The bank still filters paths/controls;
        # selection itself is structural and stays the same on readback.
        for a,b,raw in assign:
            if not raw:continue
            try:source=raw.decode(encoding)
            except UnicodeError:continue
            result.append((a,b,role,source))
    return result

def legacy_closed_display_assignments(rows,encoding):
    """A small general contract, independent of title-specific hashes.
    Prove a closed straight-line presentation event. No script, call,
    comparison, DB operation, jump, variable indirection or file read.
    Only local string variables 5..9 can be eligible.
    """
    if encoding!='cp932' or not 1<=len(rows)<=128:return []
    for op,args,indent,fields,route,extra in rows:
        if route or extra or indent:return []
        if op==0:
            if args or fields:return []
        elif op==101:
            if args or len(fields)!=1:return []
        elif op==150:
            if len(args)!=11 or args[0]&255!=32 or len(fields)!=1:return []
        elif op==122:
            if args not in tuple((1600000+i,0) for i in range(5,10))+tuple((1600000+i,0,0) for i in range(5,10)) or len(fields)!=1:return []
        else:return []
        # Dynamic or unknown control expressions invalidate the proof.
        for _,_,raw in fields:
            try:value=raw.decode(encoding)
            except UnicodeError:return []
            for token in ESCAPE.findall(value):
                if re.match(r'\\cself\[',token,re.I) and not re.fullmatch(r'\\cself\[[5-9]\]',token):return []
                if not re.fullmatch(r'\\(?:cself\[[5-9]\]|[fc]\[[0-9]{1,3}\])',token):return []
            if op==122 and ESCAPE.search(value):return []
    return [(a,b,role,src) for a,b,role,src in visible_local_assignments(rows,encoding) if role in ('dialogue','picture')]

# Exact original common resources whose 505 renderer appends the string
# parameter to its local text and displays it via picture opcode 150.
# Named call operand 0 is a command identifier, never a translation slot.
DISPLAY_CALL_LOCALE_CORES={
    'R18_BasicData_EN':'91ca88eb04d8dbf694a67dd0455ac494bc6387ddfe854ab456c2e912dde37799',
    'BasicData_EN':'e27ada2cfaaa496332a3a9d5621e6482b66407208f370ef0c6f6c97a07c1cd2f',
}
DISPLAY_CALL_CORES=frozenset(DISPLAY_CALL_LOCALE_CORES.values())
# Shared maps may call either locale's common-event definitions. Enable the
# additional literal operands only with the inspected original map AND both
# original locale cores; a map hash by itself does not prove the call target.
DISPLAY_CALL_MAPS=frozenset((
    '709dac383e91264fb0ca6136bacce7631f99c8e1422eab35ce113ce4f043d0df',
    '6553f7a2e66c4233d341fd81e06353c3a04d716c84ae70c81c9872b0d6061b43',
    '6149eebb38cfbfad06d9207cb67eb9f3045984442d769732c5200924c76fd9fc',
))
def verified_display_call_map(resource_sha,locale_cores):
    return resource_sha in DISPLAY_CALL_MAPS and locale_cores==DISPLAY_CALL_LOCALE_CORES

DISPLAY_CALL_NAME='da80e81aa3e75a7f9928f5cdeae987df399af40deed548884371c84fb6f64b9c'

# Exact MY v2.10 resource, independently recovered from the diagnostic.
# Each hashed named wrapper forwards local text 5 to common event 622,
# which draws it as a native text picture. Variable 6 is left alone:
# observed values include speaker labels. Never translate the call name.
MY_DISPLAY_CORE='cc13b4054215b417fdc867285ae09979f38dff332c7ccf04e84bdcc847d5c200'
MY_WRAPPER_NAMES=frozenset((
    '001b8028a74672bcb025038303d8b236ec5cca1a847368417ff5c93112e56acb',
    '0bcc866acc7a90935604f786b5370accf1c7382ad41254dce3dd534d50b07a94',
    '0fc0c1d75bd22e0d2cc27c062456e8000e5a277e8e81ecb2e743567c2943bd0f',
    '125a5ee783fe8e81b8732af11ce4e62f1097378f0759db0fa83fcba1763e20b9',
    '172c6b080d56eb41a32d82505ef89dc1499656772f14b698aecae2553d935d1a',
    '1b9164a8dc0f0b690a2a655e0c88e73ff36c77252356fb65ad96b1d8ad43bf16',
    '224bf96fb813bfe261138533eaacb0074fa5299a22b7897fcd7cca8fca947680',
    '29c5643a2aad2df397118591bf9d91a1e4524cf2b8242a3e53a4a2046c9eb4b4',
    '29edcd30350ea187da44c182b3695198e64551cb2616e224f4a9a34eb723300d',
    '2de025e8539b0be89558468051f0bfdc83be24c808f177b5173f6094fb95513f',
    '320574f7c2d4baffdeea4de912e5ff524f1493b53207466db3f9026727374cc1',
    '34aed5e4f6e01ba88ca872a00d3019766ff67686164915d55d0f546cc8e57e5a',
    '3aafd9093f27a93a2e8d8170a7d8f681d55e18cfc11885467168d4e6f510e8f7',
    '40f645f87925819889b5ba3438ad09d5bb996fede525cc7c70476bd85d00b8be',
    '421065c880e3b0ed5e1eee858ddebfa037c93a5a7b0472e99fa4e0f0c1dbd4fd',
    '46c373d0f5ed288c39663bd20a4141dfe7342760c3ada4ae41de751f265c3485',
    '4d1ec6065bd4e440168de1be29ffdd2fb0585bc53c8d0d1dbcc24cbf7614c3cd',
    '4e2d4495279471199af3d5e83b1856a624981e358db1a1c83b888ce6a9b36ef6',
    '5420a60a9ddb2a0dc58c234dcb4dab68143a66915d53d6df1585fb6c050621ac',
    '556da1089de3f0a50f5d3ff72d8c18e31d75eb8417fc1b7955653daf9e1fb5fd',
    '572dac61239fb72348168bb64de58f02e1de166ff2a99293fff9fb3ded59ce45',
    '5c9e0b74f82625bc941d9652d047a1c7d1d3c88e202e68ff09995b605f7d1da3',
    '5d37bcbb68cb20adbe56b015c3d6ac738c026b5ecbb86d815c9ffafb8f1acbc9',
    '63de3f3a3d48cd7eb663e2c2cfb727462f3de1b2005b7e26f76797c52b9b3e8a',
    '6746ceae1e1003086a01dd2898e74c3b854b66fdde90c1ca3d38f78eac8186e9',
    '68acaa231850e8e0ac14178faa5ae4ae2f4eeca04e57d38ad522a318f03e0aec',
    '6b8f6d7bb9a059f4b42c47453216db644f6c2fc9fdf871369725f099c31f9445',
    '6c8efce7dd81e0456835a5b9e1588caed7685e06e0eff0d80b6c8c40f998b305',
    '6e71304e77ba4c41b44a2a0c2e8e0e3462ee1431d8e711c62b387a3800375fd9',
    '701803f929b29e316a860fe2467707116ed99c1f3126312b100418e6181ce193',
    '74b06c2eed721b4a66ea9336e3a2bd9f87fb29dc339e3d5e250f12db056fb113',
    '7964576adabd7d223a5b19ba3cda29e12363c7118148758bd4470ac556664841',
    '7ad840b07b04ccefdc9c9010d4fd3751e6ce146a59acacd23a19a83d9f2474cd',
    '7e2d8849a7bf1503cd4ed646b3e517f795701b2638649adbdc6cf1f25910752f',
    '863b4133eaca831a7fcda4f8359fb225130f0b33d5546588fa4119eb9becd267',
    '87549c9093f7e17c7cbb9480dd34bbfd2187cdd35c1b5ca4fcba64a2fa0cd8b1',
    '962f151de3a89ea2bcd21752c0834aa9e2f515689b3b3e55ba36d2ed5c62ac21',
    '971051783bb9b8c8574707254b257d1f6daa8db63287e25e8c59ccf53a87a931',
    '99f1221410fa75537dd77a672513c4e38c9c1fc2e20bcdd251ba2aae44595db4',
    '9b24ec7ee64b375342ef4f7322cce59f856dbbf65e50a185ab687c8d6bea13b7',
    'a2fc5bb9f256c90d97de705a805f6c0471c8b4bc61497f7663951cd9dc5d8195',
    'a4d41c3ba98c64a35533e21f9a44e961d740689a19cc7d53ebf5e93292e5e439',
    'a9c93261573345959e97062fbb807d51fc133b3337782d4851225e5bcf57a3d9',
    'ab2f768e2974264289142e13d758f0742f166c8e0f8c8373b21d5ae0ef5aa0d2',
    'adb526f7e09fef6858f56a8b0db98dee1c02733c1c8d3bb9e0bd312482e13d9d',
    'af754ccdc671c1bf44f73dee0fd46cafa1f749ce09db4f80b3fa5144f8f8377c',
    'ba9eabc606e13f09af2d5cb4438a8582afc15f8e8640c8ad361440e027837ffe',
    'bb256e0a92d2e39dea9f54a3c553884cfd950e50334a89e2e723b54c544aafe6',
    'bf0571ef346db156f174dcdcebfe64b496f8acf4258989e95041513673f619b9',
    'c2f2abffc52f639df03d66af18ff332013e5e858208abdd4e206a423125a0de0',
    'c31fc3c67ae1b531e566f517aee2567cb295020ce3aa512211c3a21fb8bf53d9',
    'c3bafbc31aefed23481b370dfab198eefbcdf84fc19b0c42a5b0c7294e5654b0',
    'd06bad7778c7d6c611957aa31974da5eb9881fa1f5de8b26bb7815b47b57180a',
    'd2a8c5d057b927a4e952839dc841fa3e42a224cf90172f35d8e095194fa95686',
    'd31134107e19eb5fa7b209caf37cedd1c5980e7f55dab9239340c454738ff144',
    'd64d27145aaedf9573a4cde16495e5cf12caed0351349928b384939cedf7a972',
    'd8bb4ac328331f3bdef4f7ab673fd467be681b76a9a616c5381947f84a08f775',
    'dbd049aa89b160198157d1fc1fcc6b2042f33a492a3d1b989a2f44f145c35589',
    'ddc40a5fd6a163c8501cbf910ae1d93a32ce9cc01df54c8ac21a57c6888a33b6',
    'e17aee3ef8c631e7f955214fc81aa8bcd1628cc9bab0f9e2e405ae80e55afb4d',
    'e590e0ad291ad778d33f95f411c2e1387cb88325b1816834e6f5d44bd2f7a729',
    'e71a40784e7d26747acff2d61e6eb399efd26f9a5581d885ff08e2cdfcfe5760',
    'e82b76db92fbc49970e5474bd8cabb8f6dcbeb030325e7dc503c9b971c5047ab',
    'e8f9cb73d047cf05b5164e23ce1abbf2ad005f2c289dff750480798ef1dc3024',
    'e9b4eb65dbba19912f1659557ec0b2b5c40d80cd3c9d7c7192c043638367defd',
    'ea543d22bb13744dcdc0286bc69412a805938805b69a289f280a9e869a21621b',
    'ecac783ec6929d51b6371d7cf3dd71284320576f0aa685373272f2e96f923e57',
    'f7602767b311c3883ec0fae37534c47242417b35669b186c1b157d727464201c',
    'f99a4c2b436968da37fb96f6f129e6b981064d91131ce75c35408892c3714220',
))
MY_NOTICE_NAMES={
    '71257079278d8f96576ebbb75ee276db665db42c0498a2e6196888b706142394':(4113,4),
    '9ca13a3d8b77ee4bf28cc5b8a6cc6e23cb7f7f657904d64e6711e7b509959d9f':(4114,5),
}
# Event 397 compares a special literal before drawing its argument.
# Keep the sentinel unchanged, even in its forwarding wrapper 256.
MY_NOTICE_SENTINEL='17afdd23d8fb4aa399ac232b5314be15ada66fda084587c9dc5861df95b6cd53'
COS_PICTURE_CALLS={500246:(4116,7),500367:(4116,7),500654:(16781330,6),500505:(4113,4)}

# Exact call contracts observed in the local diagnostic, with no game text
# embedded. 238 splits argument 2 into a list of choices, 365 forwards a
# notification, and 1270/1271 draw profile headings (other operands are
# identifiers, image paths or values, not text slots).
MY_CONFIRM_NAME='198e989b21c67195f79d5b862baca9a0c941e5d7796a42b64f8fecb012cdf180'
MY_HINT_NAME='cb3dc539ae7c51a3420f6775a175e92c93c2ecfd9e12cb164336e465b91dd626'
# Proven bubble route: 255 forwards parameter 5 to temporary DB24/4
# via 400; read by 398 and rendered by 397. Keep the mode and call name.
MY_BUBBLE_NAME='9b6bd98f792bd1cc00266b19bb57c391a2d032a47cb8a8da4582b2eb78e5fcfe'
MY_HEADING_NAMES={
    'daf66694794761b02793f3c304cbfd1e169ff523841bab298b6665e47110fc16':((28723,8,4),),
    'cf168a26d5b182868fb36056832845011a069fa7f37f5e34d8b14971a6348685':((20548,10,5),(53316,10,5),(28740,10,5)),
}
MY_DB_PROOF=('95a92e8dcce336cc4e5873bd3ac48051b3053c509ad8a91d2aebe328d4a86f29','0bc9c3cce98b3c1fad5449323138e18be6600343af4e6cc764127ddf253dd5ad')
# Typed presentation columns only. Name/ID/asset fields stay untouched.
MY_DB_VISIBLE={(26,1):'choice',(26,2):'dialogue',(27,6):'dialogue',(28,2):'dialogue',
    (29,6):'dialogue',(43,0):'choice',(45,0):'choice',(47,0):'choice',
    (76,1):'dialogue',(77,0):'choice',(79,0):'choice',(85,1):'dialogue'}
MY_DB_PRIORITY={(27,6),(29,6),(45,0),(47,0),(47,3),(47,5),(47,7)}
def my_display_fields(profile,event,line,op,args,fields,route,common=False):
    if profile!='my-v210' or route:return {}
    if common and op==122 and event==1332 and line==210 and tuple(args)==(1600009,0) and len(fields)==1:
        return {0:'choice'}
    if op==122 and event==558 and line==104 and tuple(args)==(1600009,0) and len(fields)==1:
        return {0:'dialogue'}
    if op!=300 or len(args)<2 or args[0]!=0 or len(fields)<2 or not fields[1][2]:return {}
    name=hashlib.sha256(fields[0][2]).hexdigest()
    shape=(args[1],len(args),len(fields))
    if name==MY_CONFIRM_NAME and shape in ((16789539,8,3),(12323,7,3),(16781347,8,3)):
        # Shape must remain stable even if the optional choice list is empty.
        return {1:'dialogue',2:'choice'}
    if name==MY_HINT_NAME and shape==(4112,3,2):return {1:'dialogue'}
    if name==MY_BUBBLE_NAME and shape==(4113,4,2) and args[2]==1:return {1:'dialogue'}
    if event==1267 and shape in MY_HEADING_NAMES.get(name,()):return {1:'choice'}
    return {}

# Mixed 2.x reader. Bind only audited literal display arguments. Named
# destinations, numeric selectors, paths and unverified calls stay private.
MIXED_CORE='24700fccc75cf5e4502f3eccbd6d22446de76cf59e7a6f20f5b5f5674fdf7655'
MIXED_PROJECT='827de867f2f796b319b9a3ec4a5660465cf58da868abd71acd8898781c6238b3'
MIXED_NPC_COLUMNS=frozenset((2,3,4,5,6,7,9,11,15,16,17,18,19,20,22,24))
MIXED_CALLS={
    '0437efa34eb65c43b51487e57c6dc0c15e3500b63307772cad5229bfb4c66d6a':((4114, 5), (4115, 6)),
    'ee2019a3cc20117dd40df90f013140e641c6271e4a2faed729bc5ce5be9222d3':((4114, 5),),
    'e43c5ab7aba9c3856907cf91532c418429dad92d936f94d43577d15bd41b4bd7':((4114, 5),),
    '5322e8e247f3541de06781635e42efcb6578309a7dc0aa29ab242a93e49f7b9a':((4114, 5), (16781330, 6)),
    '5e1bc712004123b76ce8a3c3a1be9914f706b21b39acc57279c0a13fb964dba0':((4113, 4),),
    '495201d0ee5f755e2fdc8376c1e00e23b2a7b6b5c34bd488072f7c1efb13db55':((4113, 4),),
}
MIXED_LABELS={
    **{(142,i):1600006 for i in (171,174,177,348,352,356)},
    **{(142,i):1600005 for i in (229,232,313)},
    **{(142,i):1600007 for i in (254,257,260,263,268,271,274,277)},
    (159,18):1600005,(159,21):1600005,
}
def mixed_label(review,line,op,args,fields,route):
    return (op==122 and not route and len(fields)==1 and bool(fields[0][2])
            and getattr(review,'indirect_display_profile',None)=='mixed-v35'
            and getattr(review,'common_event',False)
            and args==[MIXED_LABELS.get((review.event,line)),0])

def verified_indirect_display(profile,op,args,fields,route):
    if route or len(fields)<2 or not fields[1][2]:return None
    if profile=='mixed-v35' and op==300 and len(fields)==2 and len(args)>=2 and args[0]==0:
        key=hashlib.sha256(fields[0][2]).hexdigest()
        if (args[1],len(args)) in MIXED_CALLS.get(key,()) and b'/' not in fields[1][2]:
            return 'dialogue'
    if profile=='my-v210' and op==300 and len(args)>=2 and args[0]==0:
        name=hashlib.sha256(fields[0][2]).hexdigest()
        if len(fields)==3 and len(args)==4 and args[1]==12320 and name in MY_WRAPPER_NAMES:
            return 'dialogue'
        if len(fields)==2 and MY_NOTICE_NAMES.get(name)==(args[1],len(args)) and hashlib.sha256(fields[1][2]).hexdigest()!=MY_NOTICE_SENTINEL:
            return 'dialogue'
    if profile=='cos-en' and op==210 and len(fields)==2 and not fields[0][2] and len(args)>=2 and COS_PICTURE_CALLS.get(args[0])==(args[1],len(args)):
        return 'dialogue'
    return None

class EvtextLoaderProbe:
    """Evidence only: same event reads a Data/Evtext route, tests a slash
    control and presents a local string. Never collect payload text."""
    def __init__(self):
        self.events=set();self.event=-1;self.reset()
    def reset(self):
        self.path_read=False;self.control=False;self.display=False
    def observe(self,op,args,fields,route,codec):
        if route or op not in (101,112,122):return
        # Decode only the few fields participating in the reader contract.
        try:values=[v.decode(codec) for _,_,v in fields]
        except UnicodeError:return
        if op==122 and len(args)==2 and args[1]==1280 and len(values)==1:
            value=values[0]
            if re.match(r'(?i)^Data[/\\]Evtext[/\\]',value) and re.search(r'\\cself\[\d{1,3}\]',value):
                self.path_read=True
        elif op==112 and self.path_read and any(v.startswith('/') and len(v)<=80 for v in values):
            self.control=True
        elif op==101 and self.control and len(values)==1 and re.search(r'\\cself\[\d{1,3}\]',values[0]):
            self.display=True
    def finish(self):
        if self.path_read and self.control and self.display:self.events.add(self.event)
        self.reset()

def commands(r,counts,encoding,extra=False,review=None):
    pending=None;scene_pending=None
    menu_rows=[] if isinstance(review,Slots) and getattr(review,'common_event',False) else None
    scene=getattr(review,"scene_profile",False)
    event_slot_start=len(review) if menu_rows is not None else 0
    for line in range(r.count(200000)):
        argument_at=r.p+5
        n=r.one()
        require(n>0,'PARAMETROS')
        op=r.u();args=[r.u() for _ in range(n-1)];indent=r.one()
        fields=[]
        for _ in range(r.one()):
            pos=r.p
            raw=r.string()
            fields.append((pos,r.p,raw))
        route=r.one()
        if route:
            require(route==1,'RUTA')
            r.take(6)
            for _ in range(r.count(65536)):
                r.one();r.take(r.one()*4);r.expect(b'\x01\x00')
        extra_n=r.one() if extra else 0
        if extra:r.take(extra_n)
        if menu_rows is not None:menu_rows.append((op,tuple(args),indent,fields,route,extra_n))
        counts['commands']+=1
        if isinstance(review,EvtextLoaderProbe):
            review.observe(op,args,fields,route,encoding);continue
        # Metadata only: 251 is CSV I/O, not proof of import direction or execution.
        # Record literal references to existing data paths; never synthesize commands.
        if isinstance(review,Slots) and op==251 and len(args)==5 and len(fields)==4:
            value=fields[0][2].decode(encoding,errors='replace').replace('\\','/')
            if re.fullmatch(r'(?i)Data/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.csv',value):
                key=value.casefold()
                if key in review.csv_io_refs or len(review.csv_io_refs)<256:review.csv_io_refs.add(key)
                else:review.csv_input_limited=True
                # Official WOLF 3.396.2024.913 Editor laboratory:
                # UDB CSV input created with (table,start,max)=(0,0,1)
                # and (2,3,4) encoded [table,start,0,512,max].
                # A matching input instruction is still not runtime proof.
                if (args[2:4]==[0,512] and args[0]<10000 and args[1]<10000
                        and 0<args[4]<=20000 and not any(raw for _,_,raw in fields[1:])
                        and route==0):
                    if review.csv_input_count>=4096 or key not in review.csv_io_refs:
                        review.csv_input_limited=True
                    else:
                        review.csv_input_count+=1
                        review.csv_input_refs.setdefault(key,set()).add((args[0],args[1],args[4]))
        if isinstance(review,Slots) and op==210 and args and 500000<=args[0]<510000:
            review.calls.setdefault(getattr(review,'event',-1),set()).add(args[0]-500000)
        if isinstance(review,Slots) and op==150 and fields and any(re.fullmatch(r'(?i)(?:Picture[/\\])?(?:OPtext|IntroText|TitleText)[_-]?\d+\.(?:png|bmp|jpg)',raw.decode(encoding,errors='replace')) for _,_,raw in fields):
            counts['image_text_assets']+=1
        # Verified display pipeline: assignment to S0 immediately consumed by
        # the same-indentation log event. Never replace arbitrary variables.
        if pending is not None:
            previous_indent,(start,end,raw)=pending
            if op==210 and args in ([500027,0],[500028,0]) and not fields and previous_indent==indent:
                counts['dialogue']+=1;counts['variable_dialogue']+=1
                if getattr(review,'event',-1)==110:review.priority.add(start)
                try:review.append((start,end,'dialogue',raw.decode(encoding)))
                except UnicodeError:pass
            pending=None
        if scene and scene_pending is not None:
            previous_indent,(start,end,raw)=scene_pending
            if op==210 and args==[501150,85,0,0,0,0,0,1600005,1600005,1600005,1600005,1600005] and previous_indent==indent and not fields:
                try:
                    review.append((start,end,'dialogue',raw.decode(encoding)))
                    review.events[start]=review.event
                    counts['dialogue']+=1;counts['variable_dialogue']+=1
                except UnicodeError:pass
            scene_pending=None
        if scene and op==122 and args==[1600005,0,0] and len(fields)==1:
            scene_pending=(indent,fields[0])
        if getattr(review,'variable_dialogue',False) and op==122 and args==[3000000,0] and len(fields)==1:
            pending=(indent,fields[0])
        if getattr(review,'center_choices',False) and getattr(review,'event',-1)==63 and line==48:
            # The validated message-window initializer sets Sys3 from a scale
            # which can be zero. -1 selects WOLF's native default center.
            require(op==121 and args in ([9000003,16,1600088,8192],[9000003,0xffffffff,0,0]) and not fields,'LAYOUT_CONTRATO')
            review.layout[argument_at+4]=struct.pack('<III',0xffffffff,0,0)
        role=None;selected=fields
        my_fields=my_display_fields(getattr(review,'indirect_display_profile',None),getattr(review,'event',-1),line,op,args,fields,route,common=getattr(review,'common_event',False))
        if my_fields and isinstance(review,Slots):
            for index,kind in sorted(my_fields.items()):
                start,end,raw=fields[index]
                try:source=raw.decode(encoding)
                except UnicodeError:continue
                review.append((start,end,kind,source));review.events[start]=getattr(review,'event',-1)
                if getattr(review,'map_page',None) is not None:review.slot_pages[start]=review.map_page
                if kind=='choice':
                    review.limits[start]=max(width(source)+1,int(width(source)*1.55))
                    if len(source.splitlines())>1:review.preserve_breaks.add(start)
                    counts['variable_choice']+=1
                else:counts['variable_dialogue']+=1
                counts[kind]+=1;counts['indirect_display_dialogue']+=int(kind=='dialogue')
                counts['my_verified_ui_fields']+=1
        elif op==101 and len(fields)==1:role='dialogue'
        elif op==102 and 1<=len(fields)<=20:role='choice'
        # WOLF text-picture display (low byte 0x20); not file images (0x30),
        # movement/deletion or script strings. All numeric layout operands stay intact.
        elif op==150 and len(args)>=11 and args[0]&255==32 and len(fields)==1:
            role='picture'
        elif op==250 and getattr(review,'variable_dialogue',False) and len(args)==4 and args[:2]==[0,0] and 33<=args[2]<=36 and args[3]==2 and len(fields)==4 and not any(v for _,_,v in fields[1:]):
            # Exact verified catalog: database row 0, display-choice string
            # fields 33..36. Do not translate unrelated database assignments.
            role='choice';selected=fields[:1];counts['variable_choice']+=1
        elif scene and op==122 and getattr(review,'event',-1)==77 and line in (64,69,74,79,84,89,92) and args==[1600007,0,0] and len(fields)==1:
            # Branches assign display variable 7, rendered at command 113.
            role='choice'
        elif scene and op==300 and len(fields)==2 and ((args==[0,4114,450,60,0] and fields[0][2].decode(encoding,errors='replace')=='┃　┣ミニ題名') or (args==[0,4112,0] and fields[0][2].decode(encoding,errors='replace')=='┃　┣何をしているのか表示')):
            role='choice';selected=fields[1:]
        elif scene and op==210 and len(args)==13 and args[:3]==[500012,16904277,2] and len(fields)==6 and not any(fields[i][2] for i in (0,4,5)):
            # Verified choice renderer: prompt and two visible choices.
            start,end,raw=fields[1]
            try:
                review.append((start,end,'dialogue',raw.decode(encoding)))
                review.events[start]=review.event;counts['dialogue']+=1
            except UnicodeError:pass
            role='choice';selected=fields[2:4];counts['variable_choice']+=2
        elif mixed_label(review,line,op,args,fields,route):
            role='choice';selected=fields[:1];counts['variable_choice']+=1
            review.interaction_fields[fields[0][0]]='shop_labels' if review.event==159 else 'menu_labels'
        elif verified_indirect_display(getattr(review,'indirect_display_profile',None),op,args,fields,route):
            role='dialogue';selected=fields[1:2];counts['variable_dialogue']+=1;counts['indirect_display_dialogue']+=1
        elif getattr(review,'display_call_profile',False) and op==300 and len(args)==4 and args[:2]==[0,4113] and len(fields)==2 and route==0 and hashlib.sha256(fields[0][2]).hexdigest()==DISPLAY_CALL_NAME:
            role='dialogue';selected=fields[1:];counts['variable_dialogue']+=1;counts['display_call_dialogue']+=1
        elif (getattr(review,'display_call_profile',False) and op==210 and route==0
              and len(fields)==2 and not fields[0][2] and fields[1][2]
              and ((len(args)==4 and args[:2]==[500510,4113])
                   or (len(args)==3 and args[:2]==[500220,4112]))):
            # Both exact English cores: notice/log calls carry literal text
            # in operand 1. Events 510/220 forward that string via event 519
            # into temporary table 24; event 518 draws it as a text picture.
            # Numeric parameters, empty identifier, speaker calls (529),
            # and alternative call signatures are never rewritten.
            role='dialogue';selected=fields[1:];counts['variable_dialogue']+=1;counts['notification_dialogue']+=1;counts['display_call_dialogue']+=1
        elif op==122 and getattr(review,'character_message',False) and getattr(review,'event',-1)==250 and line in (3,7) and args==[1600005,0,0] and len(fields)==1:
            role='hud'
        elif op==122 and getattr(review,'character_message',False) and getattr(review,'event',-1)==245 and line==36 and args==[1600005,0,0] and len(fields)==1:
            # Local variable 5 is directly displayed in the following choice.
            role='choice'
        elif op==210 and getattr(review,'character_message',False) and ((len(args)==4 and args[:2]==[500246,4113]) or (len(args)==5 and args[:2]==[500246,4114])) and len(fields)==2:
            role='dialogue';selected=fields[1:]
        # Count unclassified strings by opcode and field index, never expose
        # their content or auto-promote assignments / identifiers.
        marked={a for a,_,_ in selected} if role else {fields[i][0] for i in my_fields}
        for idx,(start,_,raw) in enumerate(fields):
            inventory_field(review,start,raw,encoding)
            if start not in marked:
                # These are editor comments and named call identifiers,
                # not presentation operands. Keep bytes unchanged. Other
                # unknown assignments remain in the audit, not auto-selected.
                internal=(getattr(review,'indirect_display_profile',None)=='my-v210'
                          and ((op==103 and not args and len(fields)==1) or (op==300 and idx==0 and args and args[0]==0)))
                if internal and isinstance(review,Slots) and start in review.field_inventory:
                    review.field_inventory[start]='internal'
                else:audit_field(review,start,('command',op,len(args),idx),raw,encoding)
        if role:
            group=max((width(v.decode(encoding,errors='replace')) for _,_,v in selected),default=0)
            for start,end,field in selected:
                counts[role]+=1
                try:source=field.decode(encoding)
                except UnicodeError:continue
                if review is not None:
                    review.append((start,end,role,source))
                    if isinstance(review,Slots):
                        review.events[start]=getattr(review,'event',-1)
                        if getattr(review,'map_page',None) is not None:review.slot_pages[start]=review.map_page
                        if op==300 and getattr(review,'indirect_display_profile',None)=='mixed-v35':
                            review.preserve_breaks.add(start)
                            review.interaction_fields[start]='conversation'
                        if op==101:review.native_dialogue[start]=getattr(review,'layout_group',getattr(review,'event',-1))
                        elif op==150 and role=='picture':review.picture_geometry[start]=(getattr(review,'layout_group',getattr(review,'event',-1)),tuple(args))
                    if getattr(review,'variable_dialogue',False) and getattr(review,'event',-1) in (110,111,112,113,114):review.priority.add(start)
                    if getattr(review,'opening_events',()) and getattr(review,'event',-1) in review.opening_events and role=='dialogue':review.priority.add(start)
                    if hasattr(review,'limits') and role=='choice':review.limits[start]=max(group+1,int(group*(1.25 if group<=10 else 1.55)))
                    if hasattr(review,'limits') and role in ('picture','hud'):review.limits[start]=max(width(source),int(width(source)*1.15))
    if menu_rows is not None:
        start_idx=event_slot_start
        shape=[(op,args,indent,len(fields),route,extra_n) for op,args,indent,fields,route,extra_n in menu_rows]
        fingerprint=hashlib.sha256(repr(shape).encode('utf8')).hexdigest()
        # The inspected visual menu draws five text labels twice. Bind
        # only those display commands in the exact 434-command event shape;
        # preserve coordinates, control codes and selection branch operands.
        if review.event==198 and fingerprint=='aa689782327b219c973cce9ba522f3cc10cc66d71c2740baf3868739bef192e7':
            options={a for line,(op,args,indent,fields,route,extra_n) in enumerate(menu_rows)
                     if (161<=line<=165 or 278<=line<=282) and op==150 and len(fields)==1 and len(args)==11 and args[0]==32
                     and args[1] in (16,18,20,22,24) and args[8]==1600007+args[1]
                     and args[2:8]==(0,1,1,1,255,10) and args[9:]==(100,0)
                     for a,_,_ in fields}
            if len(options)==10:
                for i in range(event_slot_start,len(review)):
                    a,b,role,source=review[i]
                    if a in options and role=='picture':
                        review[i]=(a,b,'choice',source)
                        counts['picture']-=1;counts['choice']+=1
        if review.event in (245,290) and fingerprint in MENU_SHAPES:
            for index,members in bound_menu_groups(menu_rows,encoding):
                gid=(review.event,index)
                review.menu_groups[gid]=tuple(a for a,_,_ in members)
                for a,b,source in members:
                    review.append((a,b,'choice',source));review.menu_members[a]=gid
                    review.events[a]=review.event;counts['choice']+=1;counts['variable_choice']+=1
        # Generic promotion only when every use is known and no local value
        # participates in a comparison or script/data operation.
        already={a for a,_,_,_ in review[start_idx:]}
        for a,b,role,source in (visible_local_assignments(menu_rows,encoding) if fingerprint in VISUAL_LOCAL_SHAPES else legacy_closed_display_assignments(menu_rows,encoding)):
            if a in already:continue
            already.add(a);review.append((a,b,role,source));review.events[a]=review.event
            counts[role]+=1;counts['variable_choice' if role=='choice' else 'variable_dialogue']+=1
        if len(review)>start_idx:review[start_idx:]=sorted(review[start_idx:],key=lambda row:row[0])

def map_events(data,review=None):
    r=Reader(data);r.expect(b'\0'*10+b'WOLFM\0')
    fmt=r.u();version=r.u();mode=r.one()
    if fmt==85 and (version,mode) in ((101,103),(103,105)):
        expected=r.u();size=r.u();require(size+33==len(data),'MAPA_TAMAÑO')
        data=unpack(r.take(size),expected);r=Reader(data)
    else:require(fmt in (0,85) and version==100 and mode in (101,102),'MAPA_VERSION')
    metadata_string(r,review,'map_header');r.u()
    w,h,num=r.count(8192),r.count(8192),r.count(10000)
    layers=3
    if mode==105:
        layers=r.count(12);require(layers>0 and r.u()==layers,'CAPAS')
    if num==0 and r.b[r.p:]==b'\xa0':return collections.Counter(maps=1)
    if w*h and r.u()!=0xffffffff:r.take(w*h*layers*4-4)
    counts=collections.Counter(maps=1,map_events=num)
    for _ in range(num):
        r.expect(b'o9\x30\0\0')
        event_id=r.u();metadata_string(r,review,'map_event_name');r.take(8);pages=r.count(500);r.expect(bytes(4))
        if isinstance(review,Slots):review.layout_group=event_id
        for page_index in range(pages):
            if isinstance(review,Slots):review.map_page=(event_id,page_index)
            r.expect(b'y');r.u();metadata_string(r,review,'map_page_metadata');r.take(41+6)
            for _ in range(r.count(65536)):
                r.one();r.take(r.one()*4);r.expect(b'\x01\x00')
            commands(r,counts,'utf8' if fmt else 'cp932',mode==105,review)
            width=r.u();require(width in (3,4),'PAGINA');r.take(width);r.expect(b'z')
        r.expect(b'p')
    r.expect(b'f');require(r.p==len(data),'COLA')
    return counts

def unpack(block,expected):
    require(0<expected<=32<<20,'LIMITE')
    try:
        from lz4.block import decompress
        raw=decompress(block,uncompressed_size=expected)
    except Exception:raise ValueError('COMPRESION') from None
    require(len(raw)==expected,'TAMAÑO')
    return raw

def common_events(data,review=None):
    r=Reader(data)
    if data[:10]==b'\0W\0\0OLUFC\0' and data[10] in (147,204):
        r.take(11);expected=r.u();size=r.u();require(size+19==len(data),'TAMAÑO')
        r=Reader(unpack(r.take(size),expected))
        encoding='utf8'
    elif data[:10]==b'\0W\0\0OLUFC\0' and data[10:11] in (b'\x90',b'\x91',b'\xc9',b'\xca'):
        r.take(11);encoding='utf8'
    else:
        r.expect(b'\0W\0\0OL\0FC\0\x8f')
        encoding='cp932' 
    total=r.count(10000); counts=collections.Counter(events=total)
    for event in range(total):
        r.expect(b'\x8e')
        require(r.u()==event,'INDICE')
        r.take(11)
        metadata_string(r,review,'common_event_name')
        if isinstance(review,Slots):review.event=event;review.common_event=True
        if isinstance(review,EvtextLoaderProbe):review.event=event
        commands(r,counts,encoding,data[10] in (147,204),review)
        if isinstance(review,EvtextLoaderProbe):review.finish()
        r.expect(b'\x01\0\0\0\0')
        metadata_string(r,review,'common_event_metadata');r.expect(b'\x8f')
        metadata_strings(r,review,'common_event_metadata');r.take(r.count(4096))
        for _ in range(r.count(4096)):metadata_strings(r,review,'common_event_metadata')
        for _ in range(r.count(4096)):r.take(4*r.count(4096))
        r.take(4*r.count(4096));r.expect(b'\x90');r.u()
        for _ in range(100):metadata_string(r,review,'common_event_metadata')
        r.expect(b'\x91');metadata_string(r,review,'common_event_metadata')
        marker=r.one()
        if marker==146:
            metadata_string(r,review,'common_event_metadata');r.u();r.expect(b'\x92')
        else:require(marker==145,'FIN_EVENTO')
    r.expect(bytes([{143:143,144:144,145:145,147:146,201:144,202:145,204:146}[data[10]]]));require(r.p==len(r.b),'COLA')
    return counts


# Preserve engine escape sequences, variables, format placeholders and line breaks.
ESCAPE=re.compile(r'\\E(?![A-Za-z0-9]*\[)|\\(?:[A-Za-z]+[0-9]*(?:[+-](?=\[))?|[^\w\s])(?:\[(?:[^\[\]\r\n]|\[[^\[\]\r\n]{0,100}\]){0,100}\])?|%\d*\$?[dsif]|\{[A-Za-z_]\w{0,32}\}|<<[^>\r\n]+>>')
def visible_payload(text):
    """Require at least one printable visible character, excluding engine controls."""
    if not isinstance(text,str):return False
    return any(unicodedata.category(c)[0] in ('L','N','P','S') and not c.isspace() for c in ESCAPE.sub('',text))

def width(text):
    text=ESCAPE.sub('',text)
    return max((sum(2 if unicodedata.east_asian_width(c) in ('W','F') else 0 if unicodedata.combining(c) else 1 for c in line) for line in text.splitlines()),default=0)
def translation_role(role,text,detect_picture_dialogue=True):
    if role!='picture':return role
    # A picture can be an original text-rendered narration, not just a label.
    # Text-picture command 150 is already a verified presentation slot.
    # Long or multiline prose does not become a menu because a particular
    # per-title variable profile was not recognized.
    plain=ESCAPE.sub('',text)
    return 'dialogue' if (len(plain.splitlines())>1 or width(plain)>45 or
        (len(re.findall(r"[A-Za-zÀ-ÿ]+",plain))>=7 and re.search(r'[.!?…]$',plain.strip()))) else 'choice' 
def status_panel_rows(text):
    """Independently drawn label/value rows, never narrative paragraphs.
    Each value is an engine variable plus optional units, except the [Name]
    label may contain a fixed name. Return exact separators and spans."""
    rows=re.split(r'(\r\n|\r|\n)',text)
    if len(rows)<5:return None
    result=[]
    for i,line in enumerate(rows[::2]):
        m=re.fullmatch(r'([ \t]*)(\[?)([A-Za-z][A-Za-z -]{0,38})(\]?)([ \t]*:[ \t]*)(.*)',line)
        if not m or bool(m[2])!=bool(m[4]):return None
        value=m[6]
        token=ESCAPE.match(value)
        if token and re.fullmatch(r'\\(?:v|cself|self|s|udb|cdb|sdb)\[[^\r\n]+\]',token.group(),re.I):
            if not re.fullmatch(r'[ \t]*(?:[A-Za-z]{1,5}|%)?[ \t]*',value[token.end():]):return None
        elif m[3].casefold()=='name' and re.fullmatch(r"[A-Z][a-zA-Z' -]{0,35}",value.strip()):pass
        else:return None
        result.append((m[1]+m[2],m[3],m[4]+m[5]+m[6],rows[2*i+1] if 2*i+1<len(rows) else ''))
    return result

# A single verified text-picture can draw an entire ordinary menu. Do
# not treat its independent lines as one dialogue or alter the row order.
# Match a closed vocabulary of neutral navigation labels only; one unknown
# title-cased single-word row may be retained literally, never sent to MT.
PLAIN_MENU_LABELS=frozenset({
    'items','item','techniques','skills','status','equipment','equip','save','load',
    'config','settings','options','system','title','title screen','return to office',
    'objectives','objective','map','back','go back','exit','quit','continue',
    'new game','start','load game','save game','tutorial','help',
})
def plain_menu_rows(text):
    parts=re.split(r'(\r\n|\r|\n)',text)
    rows=parts[::2]
    if rows and not rows[-1] and len(rows)>1:rows=rows[:-1]
    if not 4<=len(rows)<=20:return None
    result=[];known=set();unknown=0
    for i,row in enumerate(rows):
        m=re.fullmatch(r'([ \t]*)([A-Za-z][A-Za-z ]{0,39}?)([ \t]*)',row)
        if not m:return None
        pre,label,post=m.groups();key=label.casefold()
        ending=parts[2*i+1] if 2*i+1<len(parts) else ''
        if key in PLAIN_MENU_LABELS:
            if key in known:return None
            known.add(key);result.append((pre,label,post,ending))
        elif re.fullmatch(r'[A-Z][a-z]{1,23}',label) and not unknown:
            unknown+=1;result.append((row,'','',ending))
        else:return None
    return result if len(known)>=4 else None

def drawn_label_rows(text):
    return status_panel_rows(text) or plain_menu_rows(text)

def compatible(text):
    text=text.translate(str.maketrans({'—':'-','–':'-','‑':'-','−':'-','…':'...','“':'"','”':'"','„':'"','‘':"'",'’':"'",'ʼ':"'",'‹':"'",'›':"'",'«':'"','»':'"','¿':'','¡':'',' ':' ',' ':' ','：':':'}))
    return text.translate(str.maketrans('áéíóúüñÁÉÍÓÚÜÑ','aeiouunAEIOUUN'))
def display_encoding(text,codec,ascii_compat=False):
    """Only normalize visible typography. Reject unknown glyphs; never use '?'."""
    normalized=0;out=[]
    for i,part in enumerate(re.split('('+ESCAPE.pattern+')',text)):
        if i%2:out.append(part);continue
        current=compatible(part) if ascii_compat or codec=='cp932' else part
        if codec=='cp932':
            chars=[]
            for c in current:
                try:c.encode(codec);chars.append(c);continue
                except UnicodeEncodeError:pass
                # Safe transliteration for Latin diacritic variants only.
                base=''.join(q for q in unicodedata.normalize('NFKD',c) if not unicodedata.combining(q))
                if base and all(q.isascii() and q.isalpha() for q in base) and 'LATIN' in unicodedata.name(c,''):
                    chars.append(base)
                elif c in ('\u200b','\ufeff'):continue
                else:raise UnicodeEncodeError(codec,c,0,1,'unsupported display glyph')
            current=''.join(chars)
        if current!=part:normalized+=1
        out.append(current)
    result=''.join(out);result.encode(codec)
    return result,normalized

LANGUAGE_IDS=frozenset({'ENG','JPN','KOR','CHS','CHT','ZH-cn','ZH-tw','EN','JA','JP','CN','TW'})

class Slots(list):
    def __init__(self,character_message=False,center_choices=False,variable_dialogue=False):
        super().__init__();self.limits={};self.character_message=character_message;self.center_choices=center_choices;self.variable_dialogue=variable_dialogue;self.layout={};self.priority=set();self.ui_priority={};self.calls={};self.events={};self.slot_pages={};self.native_dialogue={};self.picture_geometry={};self.audit_fields={};self.audit_limited=False;self.field_inventory={};self.field_count=0;self.metadata_fields=collections.Counter();self.map_registry_ids=set();self.map_registry_counts=collections.Counter();self.inventory_limited=False;self.csv_io_refs=set();self.csv_input_refs={};self.csv_input_count=0;self.csv_input_limited=False;self.menu_groups={};self.menu_members={};self.npc_scripts=set();self.typed_npc_scripts=set();self.interaction_fields={};self.preserve_breaks=set()
def dialogue_geometry(slots):
    # Inference from original, plain direct message commands in the same
    # event. A custom renderer or control sequence is not assumed to wrap.
    from wolf_bank import speaker
    samples=collections.defaultdict(list)
    for start,_,role,src in slots:
        if start not in slots.native_dialogue or ESCAPE.search(src):continue
        clean=src[len(speaker(src)):]
        rows=src.splitlines()
        if width(clean)>=12 and 1<=len(rows)<=4:
            samples[slots.native_dialogue[start]].append((width(clean),len(rows)))
    geometry={}
    for group,rows in samples.items():
        if len(rows)<6 or max(r for _,r in rows)<2:continue
        widths=sorted(w for w,_ in rows);cols=widths[int((len(widths)-1)*.95)]
        if cols<24:continue
        geometry[group]=(min(56,cols),max(r for _,r in rows))
    return geometry

def picture_capacity(slots):
    # Compare messages displayed using the exact same drawing arguments,
    # inside the same event. Never borrow capacities across UI elements.
    groups=collections.defaultdict(list)
    for start,_,role,src in slots:
        group=slots.picture_geometry.get(start)
        if not group or ESCAPE.search(src) or role!='picture':continue
        if width(src)<18 or len(src.splitlines())>4:continue
        groups[group].append(width(src))
    return {key:min(72,sorted(values)[int((len(values)-1)*.9)]) for key,values in groups.items()
            if len(values)>=8 and max(values)>=32 and max(values)-min(values)>=12}

def wrap_dialogue(src,dst,columns,rows):
    """Return a complete reflow or None; no truncation/new commands/pages."""
    from wolf_bank import speaker
    if width(dst)<=columns and len(dst.splitlines())<=rows:return dst
    if ESCAPE.search(src) or ESCAPE.search(dst):return None
    source_actor=speaker(src);actor=speaker(dst)
    if bool(source_actor)!=bool(actor):return None
    newline='\r\n' if '\r\n' in dst else '\r' if '\r' in dst and '\n' not in dst else '\n'
    body=dst[len(actor):]
    paragraphs=re.split(r'((?:\r\n|\r|\n)[ \t]*(?:\r\n|\r|\n)(?:(?:[ \t]*)(?:\r\n|\r|\n))*)',body)
    result=[]
    for i,part in enumerate(paragraphs):
        if i%2:result.append(part);continue
        words=part.split();lines=[];line=''
        for word in words:
            if width(word)>columns:return None
            candidate=(line+' '+word).strip()
            if line and width(candidate)>columns:lines.append(line);line=word
            else:line=candidate
        if line:lines.append(line)
        result.append(newline.join(lines))
    value=actor+''.join(result)
    if width(value)>columns or len(value.splitlines())>rows or re.findall(r'\S+',value)!=re.findall(r'\S+',dst):return None
    return value

def read_project(data,codec,review=None):
    r=Reader(data);types=[]
    for _ in range(r.count(1000)):
        name=metadata_string(r,review,'project_table_name').decode(codec)
        fields=[metadata_string(r,review,'project_column_name').decode(codec) for _ in range(r.count(500))]
        for _ in range(r.count(100000)):metadata_string(r,review,'project_row_name')
        metadata_string(r,review,'project_metadata');r.take(r.count(500));r.take(r.count(500)*5)
        for _ in range(r.count(500)):
            for _ in range(r.count(10000)):metadata_string(r,review,'project_metadata')
        for _ in range(r.count(500)):r.take(r.count(10000)*4)
        r.take(r.count(500)*4);types.append((name,fields))
    require(r.p==len(data),'PROJECT_COLA');return types
def registered_map_id(value):
    """Hash an ordinary WOLF MapData-relative filename, never a raw path.
    No path is followed, resolved, or created by this audit.
    """
    if not isinstance(value,str) or not value or value!=value.strip():return None
    name=value.replace('\\','/').casefold()
    for prefix in ('data/mapdata/','mapdata/'):
        if name.startswith(prefix):
            name=name[len(prefix):];break
    if not name.endswith('.mps') or any(c in name for c in (':','\0','*','?','"','<','>','|')):return None
    if any(part in ('','.','..') for part in name.split('/')):return None
    return hashlib.sha256(name.encode('utf8',errors='surrogatepass')).hexdigest()

def system_map_schema(table,fields):
    # Engine documentation identifies System DB type 0 as the map registry.
    # Match its actual typed title and file column before looking at any cell.
    t=unicodedata.normalize('NFKC',table).strip().casefold()
    f=unicodedata.normalize('NFKC',fields[0]).strip().casefold() if fields else ''
    return (t,f) in (('マップ設定','マップファイル名'),('map settings','map file name'))

def interaction_database_role(table,field):
    """Explicit native presentation columns. Keep actor IDs, names, prices,
    filenames, script operands, condition fields and arbitrary metadata out."""
    t=unicodedata.normalize('NFKC',table).strip().casefold()
    f=unicodedata.normalize('NFKC',field).strip().casefold()
    if t in ('道具','アイテム','技能','武器','防具','ステート','items','item','skills','weapons','armor','armour','equipment','states'):
        if f in ('名前','name','item name','skill name','weapon name','armor name','armour name','equipment name','state name','display name'):
            return 'choice','shop_labels'
        if f in ('説明','説明文','説明(1行)','解説(2行)','description','help text','使用時文章','発動時文章','付与時文章','解除時文章','use message','activation message','apply message','remove message'):
            return 'dialogue','shop_help'
    # Explicit typed presentation fields used by older WOLF databases.
    # Do not accept generic item indices, numeric values, resource paths or NPC names.
    if t in ('コンフィグ','configuration','config','settings'):
        if re.fullmatch(r'項目(?:[0-9]|10)',f) or re.fullmatch(r'option (?:[0-9]|10)',f):return 'choice','menu_labels'
        if f in ('説明','説明文','description','help text'):return 'dialogue','menu_help'
    if t in ('npc','npcs') and f in ('盗み失敗時台詞','失敗時台詞','failure dialogue','failure message'):return 'dialogue','conversation'
    if t in ('採取','gathering','harvesting') and f in ('失敗台詞した時の台詞','失敗時台詞','failure dialogue','failure message'):return 'dialogue','conversation'
    if t in ('敵','enemies','enemy'):
        if f in ('登場時台詞','敵が敗北した時の台詞','敵が勝利した時の台詞','攻撃を受けた時の台詞1','攻撃を受けた時の台詞2','弱点つかれた時の台詞','appearance message','defeat message','victory message','hit message','weakness message'):
            return 'dialogue','battle'
    if t in ('敵/ai','enemy/ai','enemy ai') and f in ('台詞','dialogue','message'):
        return 'dialogue','battle'
    if t in ('クイズ','quiz','quizzes'):
        if f in ('問','question'):return 'dialogue','quiz'
        if f in ('1','2','3','4','answer 1','answer 2','answer 3','answer 4'):return 'choice','quiz'
    if t=='デートキャラ' and f in ('ヒント会話','正解会話','不正解会話'):
        return 'dialogue','conversation'
    return None

def typed_npc_conversation(table,field):
    t=unicodedata.normalize('NFKC',table).strip().casefold()
    f=unicodedata.normalize('NFKC',field).strip().casefold()
    return t in ('npc','npcs') and f in ('会話内容','conversation content','conversation text')

def database_role(table,field,row=None):
    field=unicodedata.normalize('NFKC',field).strip()
    # Explicit display-message column in event-info databases, including
    # modern WolfTL exports. Do not infer a role from arbitrary value prose.
    table_norm=unicodedata.normalize('NFKC',table).strip()
    t=table_norm.casefold();f=field.casefold()
    interaction=interaction_database_role(table,field)
    if interaction:return interaction[0]
    if t in ('skills','skill tree','skill definitions','abilities'):
        if f in ('skill name','ability name','display name'):return 'choice'
        if re.fullmatch(r'(?:level [1-9][0-9]? description|skill description|ability description)',f):return 'dialogue'
    if t in ('menu labels','system labels','ui labels','interface labels'):
        if f in ('label','display text','button text'):return 'choice'
        if f in ('tooltip','help text'):return 'dialogue'
    # Explicitly named player-visible goal text, status messages and speech
    # bubbles. Do not infer meaning from arbitrary strings or table indices.
    if table_norm=='選択肢説明' and re.fullmatch(r'選択肢(?:[1-9]|10)',field):return 'dialogue'
    if table_norm=='クエストデータ':
        if field in ('クエスト名','場所','報酬内容'):return 'choice'
        if field in ('クエスト説明','クエストクリア条件'):return 'dialogue'
    # Dedicated skill-tree columns: names and level descriptions are
    # presentation, but the adjacent flag, numeric costs, and IDs are not.
    if table_norm=='スキル':
        if field=='スキル名':return 'choice'
        if re.fullmatch(r'┣\s*レベル[1-3]\s*説明文',field):return 'dialogue'
    if table_norm=='技能' and field in ('使用時文章[移動](人名~','使用時文章[戦闘](人名~','失敗時文章[(対象)～]'):return 'dialogue'
    if table_norm=='目標テキスト' and field in ('目標','期限'):return 'dialogue'
    if table_norm=='探索ふきだし' and field in ('開始','ポジティブ','ネガティブ','取得'):return 'dialogue'
    # Typed UI columns independently found in the MY and Cosplayer schemas.
    # Never select actor names, sender names, user handles, paths or command IDs.
    if table_norm=='つぶやきデータ' and (field=='内容' or re.fullmatch(r'【[A-Z]】┗リプライ内容',field)):return 'dialogue'
    if table_norm=='メールデータ' and field=='件名':return 'choice'
    if table_norm=='メールデータ' and field in ('本文','内容','メール本文','メール内容'):return 'dialogue'
    if table_norm=='心身状態データ' and field=='吹き出し内容':return 'dialogue'
    if table_norm=='実績リスト' and field in ('実績名',):return 'choice'
    if table_norm=='実績リスト' and field in ('実績解除ヒントテキスト','詳細説明テキスト'):return 'dialogue'
    if table_norm=='Ev再生データ' and field=='イベント名称':return 'choice'
    if table_norm=='画像ギャラリー用' and field=='ピクチャタイトル':return 'choice'
    if table_norm=='マップ設定' and field=='表示マップ名':return 'choice'
    if table_norm=='惨劇スケジュール' and field=='エピソード名称':return 'choice'
    if table_norm=='┗ ┗ 惨劇ヒント項目' and re.fullmatch(r'(?:説明文|項目内容)\([12]段階\)',field):return 'dialogue'
    if table_norm=='【お店】各セリフ設定' and re.fullmatch(r'【[0-9]+回目】.+のセリフ',field):return 'dialogue'
    if table_norm=='【RPG】装備' and field=='装備の説明':return 'dialogue'
    if table_norm=='トランプデータ' and field=='カード名':return 'choice'
    if table_norm=='ランダム入手:月花' and field=='入手無し表示文':return 'dialogue'
    if table_norm in ('状態設定','【RPG】状態設定') and field in ('状態異常の説明','行動制限時文章(空欄:ナシ','発生時の文章[(人名)~]','回復時の文章[(人名)~]'):return 'dialogue'
    if table_norm=='状態設定':
        if field=='状態名':return 'choice'
        if field in ('発生時の文章[(人名)~]','発生時の文章[(人名)～]','回復時の文章[(人名)~]','回復時の文章[(人名)～]'):return 'dialogue'
    if table_norm=='用語設定' and field in ('[セーブ]セーブ時メッセージ','[セーブ]ロード時メッセージ'):return 'dialogue'
    if table_norm=='┗装備タイプ' and field=='装備タイプ名(剣・鎧など)':return 'choice'
    if field=='表示メッセージ' and re.fullmatch(r'[\w・]{0,40}Ev基本情報',table_norm,re.I):return 'dialogue'
    if re.fullmatch(r'特殊処理設定(?:\([^()]{1,16}\))?',table_norm) and re.fullmatch(r'選択肢[1-9][0-9]?',field):return 'choice'
    # Typed localization columns: English slot 2 is verified by the
    # project's schema, not inferred from arbitrary strings or file paths.
    # Explicit English columns of the multilingual catalog. Never localize
    # character names, spell/layout tokens, IDs, notes or other languages.
    if field=='英語':
        m=re.fullmatch(r'【Txt(\d{2})】(.+)',table)
        if m:
            allowed={'01':'地名','03':'アイテム名','04':'ワナ名','05':'単語','06':'メニュー名','07':'アイテム仮名','08':'リザルト','09':'ワナ説明','10':'アイテム説明','11':'使用関連','12':'システム文','13':'イベント会話','15':'武器タグ','16':'防具タグ'}
            if allowed.get(m[1])==m[2]:return 'dialogue' if m[1] in ('09','10','11','12','13') else 'choice'
    if unicodedata.normalize('NFKC',table)=='メイン' and re.fullmatch(r'選択肢文字[1-4]',field):return 'choice'
    if table=='ゲーム内テキスト':
        if field=='Language2':return None if row==1 else 'choice' # immutable language-directory ID
        if re.fullmatch(r'説明[12]_Language2',field):return 'dialogue'
    if table=='料理・特性テキスト':
        if field=='商品名 言語2':return 'choice'
        if field=='説明文 言語2':return 'dialogue'
    if table=='名称テキスト' and field=='説明文 言語2':return 'dialogue'
    if table=='客層' and field=='表示名-言語2':return 'choice'
    if table=='店舗設備':
        if field=='設備名称-英':return 'choice'
        if field=='説明文-英':return 'dialogue'
    if table=='用語設定' and field.startswith(('[メニュー]','[ステータス]')):return 'choice'
    if table=='システム設定' and re.fullmatch(r'■特殊メニュー[A-Z]名称',field):return 'choice'
    if table=='曜日、時間帯' and re.fullmatch(r'曜日、時間帯[0-6]',field):return 'choice'
    if table=='主人公状態変化・ヒロイン気持ち' and re.fullmatch(r'段階[0-9]+',field):return 'choice'
    if table=='戦闘コマンド' and field=='コマンド名':return 'choice'
    if (table,field) in {('★カタログ一覧','カタログ名'),('★自室のメニュー','メニュー名'),('★曜日一覧','英語')}:return 'choice'
    if (table,field) in {('技能','技能の名前'),('アイテム','アイテム名'),('武器','武器の名前'),('防具','防具の名前'),('状態設定','表示名')}:
        return 'choice'
    # Explicit typed message catalogs: only known presentation column names
    # in named dialogue/message tables. Never localize row IDs or script fields.
    norm=unicodedata.normalize('NFKC',table).strip().casefold()
    display_table=norm in ('dialogues','dialogue','messages','message','npc dialogues','npc dialogue','event dialogue','event dialogues','event messages','会話','台詞','セリフ','イベント会話','会話テキスト','メッセージ')
    if display_table and field.casefold() in ('text','message','dialogue','line','english','english text','英語','本文','文章','会話文','台詞','セリフ','メッセージ'):return 'dialogue'
    if field in ('説明','アイテム説明','スキル説明','解説','Description','Help Text'):return 'dialogue' 
    if table in ('技能','アイテム','武器','防具','戦闘コマンド') and re.fullmatch(r'(?:説明文|武器の説明|防具の説明|コマンドの説明文)(?:\[2行まで可\])?',field):
        return 'dialogue'
    return None
class _BoundDatabaseSchema:
    """Internal schema from a fully matched open native database and its export."""
    def __init__(self,tables):
        self.tables=tuple((name,tuple(fields)) for name,fields in tables)

def is_open_database(data):
    return (len(data)>=11 and data[:6]==b'\0W\0\0OL' and data[6] in (0,85)
            and data[7:10]==b'FM\0' and data[10] in (193,194,195,196))

def database_payload(data,strict=True):
    # Retain the pre-existing parser contract for an ordinary native project;
    # the export fallback additionally requires a known encoding marker.
    require(len(data)>=11 and data[:6]==b'\0W\0\0OL' and
            data[7:10]==b'FM\0' and data[10] in (193,194,195,196)
            and (not strict or is_open_database(data)),'DB_VERSION')
    codec='utf8' if data[6]==85 else 'cp932'
    fmt=data[10]
    compressed=fmt==196
    if compressed:
        require(len(data)>=19 and int.from_bytes(data[15:19],'little')+19==len(data),'DB_TAMAÑO')
        body=unpack(data[19:],int.from_bytes(data[11:15],'little'))
    else:body=data[11:]
    return codec,fmt,data[:11],compressed,body

# Exact inspected NPC master (UDB 28, field 6). Event 240 reads
# the field, splits its script and populates temporary CDB 20 for drawing.
NPC_SCRIPT_PROOFS=(
    '7e802415a1952beb89e703321d90851c889002ba59ca06df966409702ee948dc',
    'e91ee72544b81d56febf00c9deb26bbea1702a989b146a85b7128174fc0e379f',
)
NPC_LINE_BREAK=re.compile(r'(\r\n|\r|\n)')
def npc_line_visible(line):
    # The interpreter tests the first three characters, then processes
    # line-leading !/% and #/escape data. Never send directives to OPUS.
    x=line.lstrip()
    return bool(re.search(r'[A-Za-zÀ-ÿ]',x) and
                not x.startswith(('END','///','VAL','EVT','CEL','PFD','!','%','#','@','$','<','=','/','\\','['))
                and not any(c in line for c in ('#','%','\\','\0','\t')) and
                not any(unicodedata.category(c)=='Cc' for c in line))
def typed_npc_line_visible(line):
    # In the typed NPC conversation column, only verified color/icon controls
    # may appear alongside prose. All slash commands, actor labels, page
    # delimiters and other directives remain byte-identical.
    visible=re.sub(r'\\[cCiI]\[[0-9]{1,6}\]','',line)
    txt=visible.strip()
    if re.fullmatch(r"[A-Za-zÀ-ÿぁ-ヿ一-鿿0-9 .’'・-]{1,35}[:：]",txt):return False
    if txt.endswith((':','：')):return False
    if txt.startswith('*') and not re.match(r"^\*[^*/\\#%\r\n]+\*",txt):return False
    if txt.startswith(('@','#','$','<','[','【','※','◆','■','●','＞','>','＝','=')):return False
    if any(c in visible for c in ('<','>','{','}','|','_','=')):return False
    if npc_line_visible(visible):return True
    return bool(re.search(r'[ぁ-ヿ一-鿿]',txt) and not txt.startswith(('END','VAL','EVT','CEL','PFD','!','%','/','\\')) and
                not any(c in visible for c in ('#','%','\\','\0','\t')) and
                not any(unicodedata.category(c)=='Cc' for c in visible))

def npc_script_parts(text,typed=False):
    # Keep the line endings between each page and command exactly; pages
    # contain only consecutive visible text. A separator is never translated.
    pieces=NPC_LINE_BREAK.split(text);result=[];page=''
    for i in range(0,len(pieces),2):
        line=pieces[i];ending=pieces[i+1] if i+1<len(pieces) else ''
        if (typed_npc_line_visible(line) if typed else npc_line_visible(line)):
            if page:page+=pending
            page+=line;pending=ending
        else:
            if page:result.extend(((True,page),(False,pending)));page=''
            result.extend(((False,line),(False,ending)))
    if page:result.extend(((True,page),(False,pending)))
    return tuple((active,value) for active,value in result if value)
def npc_script_shape(text,typed=False):
    # Protected directives, empty lines, separators, and page boundaries
    # are part of structure, even inside a length-prefixed string.
    return tuple((active,(tuple(NPC_LINE_BREAK.findall(value)),tuple(ESCAPE.findall(value))) if active and typed else tuple(NPC_LINE_BREAK.findall(value)) if active else value) for active,value in npc_script_parts(text,typed))
def npc_script_value(source,lookup,codec,ascii_compat=False,typed=False):
    result=[];applied=pending=normalized=0
    for active,value in npc_script_parts(source,typed):
        if not active:result.append(value);continue
        translated=lookup(value)
        if translated and translated!=value:
            try:converted,n=display_encoding(translated,codec,ascii_compat)
            except UnicodeError:converted=value;n=0
            if (converted!=value and NPC_LINE_BREAK.findall(value)==NPC_LINE_BREAK.findall(converted)
                and all((typed_npc_line_visible(line) if typed else npc_line_visible(line)) for line in NPC_LINE_BREAK.split(converted)[::2])
                and ESCAPE.findall(value)==ESCAPE.findall(converted)):
                result.append(converted);applied+=1;normalized+=n;continue
        result.append(value);pending+=1
    target=''.join(result)
    require(npc_script_shape(source,typed)==npc_script_shape(target,typed),'NPC_SCRIPT_CONTROL')
    return target,applied,pending,normalized

# Scheduling hint only: never promote an unverified database field to a
# translatable slot. Ordinary reference pages and price information are
# separate from narrative and arbitrary mail bodies.
UI_PRICE_CONTEXT=re.compile(r"\b(?:price(?:d|s)?|cost(?:s)?|discount(?:s)?|yen|precio(?:s)?|coste(?:s)?|costo(?:s)?|descuento(?:s)?|cuesta(?:n)?|valor(?:es)?)\b",re.I)
def ordinary_price_context(text):
    return bool(UI_PRICE_CONTEXT.search(ESCAPE.sub('',text)))

def database_ui_priority(table,field,source,role,row=None):
    if role not in ('choice','dialogue') or database_role(table,field,row)!=role:return None
    t=unicodedata.normalize('NFKC',table).strip().casefold()
    f=unicodedata.normalize('NFKC',field).strip().casefold()
    if role=='choice':
        if t in ('menu labels','system labels','ui labels','interface labels'):return 'labels'
        return None
    lines=[line.strip(' \t■○●・-') for line in ESCAPE.sub('',source).splitlines() if line.strip()]
    if not lines:return None
    heading=lines[0]
    if t in ('menu labels','system labels','ui labels','interface labels'):return 'help'
    # No priority for arbitrary personal text. Require an ordinary
    # reference/help heading in a known visible description/body field.
    if (re.search(r"\b(?:manual|tutorial|instructions)\b",heading,re.I) and
        re.search(r"\b(?:game|controls|basics|menu|settings|movement)\b",heading,re.I)):return 'help'
    if (len(lines)>=3 and re.search(r"\b(?:lifestyle|travel|transport|shopping|town|map|location|public services)\b",heading,re.I)
        and re.search(r"\b(?:information|guide|directory)\b",heading,re.I)
        and sum(line.lstrip().startswith(('○','●','■','・')) for line in source.splitlines())>=2):return 'help'
    if ordinary_price_context(source) and re.search(r"\d+\s*(?:/\s*\d+|%)",source):return 'price'
    return None

def database(body,project,codec,fmt,review,evidence=None):
    r=Reader(body)
    schema=project.tables if isinstance(project,_BoundDatabaseSchema) else read_project(project,codec,review)
    mixed_project=isinstance(project,bytes) and hashlib.sha256(project).hexdigest()==MIXED_PROJECT
    n=r.count(2000)
    require(n==len(schema),'DB_SCHEMA');counts=collections.Counter(database=1,tables=n)
    if evidence is not None:require(len(evidence)==n,'DB_EXPORT_TABLAS')
    for table_idx,(table,fields) in enumerate(schema):
        require(r.u()==0xfffffffe,'DB_TIPO');id_mode=r.u()
        fields_count=r.count(512)
        # WOLF 3.x data ID method 120000 stores a metadata string before
        # field indices. The string stays byte-identical; EOF is validated.
        if fmt==196 and id_mode==120000:r.string().decode(codec)
        ids=[r.u() for _ in range(fields_count)]
        require(len(ids)==len(fields) or (not ids and tuple(fields)==('',)),'DB_CAMPOS')
        ss=[i for i,v in enumerate(ids) if v//1000==2];ii=[i for i,v in enumerate(ids) if v//1000==1]
        require(len(ss)+len(ii)==len(ids) and all([ids[i]%1000 for i in slots]==list(range(len(slots))) for slots in (ss,ii)),'DB_INDICES')
        rows=r.count(200000)
        duplicate_fields={v for v,n in collections.Counter(fields).items() if n>1} if isinstance(project,_BoundDatabaseSchema) else set()
        map_registry=(table_idx==0 and 0 in ss and system_map_schema(table,fields) and not isinstance(project,_BoundDatabaseSchema))
        if map_registry and isinstance(review,Slots):review.map_registry_counts['schema_verified']=1
        if evidence is not None:
            exported=evidence[table_idx]
            require(len(exported)==rows,'DB_EXPORT_FILAS')
        for row in range(rows):
            if evidence is None:r.take(len(ii)*4)
            else:
                record=exported[row]
                require(isinstance(record,dict) and isinstance(record.get('data'),list),'DB_EXPORT_FILA')
                cells=record['data']
                require(len(cells)==len(ids),'DB_EXPORT_CAMPOS')
                for i,cell in enumerate(cells):
                    require(isinstance(cell,dict) and cell.get('name')==fields[i] and 'value' in cell,'DB_EXPORT_CELDA')
                for i in ii:
                    value=cells[i]['value'];native=r.u()
                    require(type(value) is int and -(1<<31)<=value<1<<32 and native==(value&0xffffffff),'DB_EXPORT_NUMERO')
            for i in ss:
                start=r.p;raw=r.string();source=raw.decode(codec)
                if evidence is not None:
                    value=cells[i]['value']
                    require(isinstance(value,str) and source==value,'DB_EXPORT_TEXTO')
                if review is None:continue
                if map_registry and i==0 and isinstance(review,Slots):
                    review.map_registry_counts['rows']+=1
                    ident=registered_map_id(source)
                    if not source:review.map_registry_counts['empty']+=1
                    elif ident:
                        review.map_registry_counts['valid_rows']+=1
                        review.map_registry_ids.add(ident)
                    else:review.map_registry_counts['unrecognized_rows']+=1
                field=fields[i]
                role=database_role(table,field,row)
                interaction=interaction_database_role(table,field)
                typed_npc=(not isinstance(project,_BoundDatabaseSchema) and typed_npc_conversation(table,field))
                # The repeated NPC columns contain multiple independent
                # pages interleaved with actor names and slash commands.
                if mixed_project and table_idx==2 and i in MIXED_NPC_COLUMNS and NPC_LINE_BREAK.search(source):
                    typed_npc=True
                if typed_npc and any(active for active,_ in npc_script_parts(source,True)):
                    role='dialogue';review.npc_scripts.add(start);review.typed_npc_scripts.add(start)
                    counts['npc_script_fields']+=1;interaction=('dialogue','npc')
                if getattr(review,'my_db_profile',False):
                    role=MY_DB_VISIBLE.get((table_idx,i),role)
                    if (table_idx,i) in MY_DB_PRIORITY or table_idx==63 and role=='dialogue':review.priority.add(start)
                if (getattr(review,'npc_script_profile',False) and table_idx==28 and i==6
                    and len(fields)==7 and unicodedata.normalize('NFKC',table)=='マップキャラ配置マスタ' and field=='テキスト'
                    and any(active for active,_ in npc_script_parts(source))):
                    role='dialogue';review.npc_scripts.add(start);counts['npc_script_fields']+=1
                    if row<40:review.priority.add(start)

                # Export-only labels must be explicitly scoped to their table.
                # Generic description fields and duplicate names are not safe
                # evidence of a presentation role without the original project.
                if isinstance(project,_BoundDatabaseSchema) and (
                        unicodedata.normalize('NFKC',field).strip() in
                        ('説明','アイテム説明','スキル説明','解説','Description','Help Text')
                        or field in duplicate_fields):
                    role=None
                inventory_field(review,start,raw,codec)
                if role:
                    counts[role]+=1;review.append((start,r.p,role,source))
                    if interaction and role==interaction[0] and source.strip():
                        review.interaction_fields[start]=interaction[1]
                    hint=database_ui_priority(table,field,source,role,row)
                    if hint and isinstance(review,Slots):review.ui_priority[start]=hint
                    if unicodedata.normalize('NFKC',table).strip()=='スキル' and database_role(table,field,row):review.priority.add(start)
                    if table=='【Txt13】イベント会話' and 90<=row<=150 and fields[i]=='英語':review.priority.add(start)
                    # Typed game menu/system labels: translate before the
                    # long item and dialogue lists, without touching IDs.
                    if fmt==195 and role=='choice' and ((table=='用語設定' and unicodedata.normalize('NFKC',field).startswith('[メニュー]')) or (table=='システム設定' and re.fullmatch(r'■特殊メニュー[A-Z]名称',unicodedata.normalize('NFKC',field).strip()))):review.priority.add(start)
                else:audit_field(review,start,('database',table_idx,i,0),raw,codec)
    r.expect(bytes([fmt]));require(r.p==len(body),'DB_COLA');return counts

def bind_open_database(data,export,ascii_compat=False):
    """Recover presentation column names only, never recreate a database.

    The original native container must be readable. Every field index,
    row count, numeric operand and string value has to agree with the export
    before accepting a schema. The normal native writer preserves the original
    layout/IDs and verifies readback. No protected/unknown format is accepted.
    """
    codec,fmt,_,_,body=database_payload(data)
    require(isinstance(export,dict) and isinstance(export.get('types'),list),'DB_EXPORT_ESQUEMA')
    types=export['types']
    require(len(types)<=2000,'DB_EXPORT_LIMITE')
    schema=[];evidence=[];cells_total=0
    def valid_name(value):return isinstance(value,str) and len(value)<=4096 and '\0' not in value
    for table in types:
        require(isinstance(table,dict) and valid_name(table.get('name')) and
                isinstance(table.get('fields'),list) and isinstance(table.get('data'),list),'DB_EXPORT_TABLA')
        fields=table['fields'];rows=table['data']
        require(len(fields)<=512 and len(rows)<=200000,'DB_EXPORT_LIMITE')
        require(all(isinstance(f,dict) and valid_name(f.get('name')) for f in fields),'DB_EXPORT_ESQUEMA')
        # Bound both CPU use and allocations even for a compact/malformed JSON.
        cells_total+=max(1,len(fields))*len(rows)
        require(cells_total<=250000,'DB_EXPORT_LIMITE')
        schema.append((table['name'],[f['name'] for f in fields]));evidence.append(rows)
    proof=_BoundDatabaseSchema(schema)
    database(body,proof,codec,fmt,None,evidence)
    return Resource(data,proof,ascii_compat)

class Resource:
    """Offsets accepted only after full schema/EOF validation."""
    def __init__(self,data,project=None,ascii_compat=False,character_message=False,center_choices=False,variable_dialogue=False,scene_profile=None,display_call_profile=None,npc_script_profile=None,indirect_display_profile=None):
        self.source=data;self.project=project;self.ascii_compat=ascii_compat;self.character_message=character_message;self.probe_pairs=[]
        self.export_schema_bound=isinstance(project,_BoundDatabaseSchema)
        self.center_choices=center_choices;self.variable_dialogue=variable_dialogue;self.slots=Slots(character_message,center_choices,variable_dialogue);self.slots.opening_events=(73,72) if __import__('hashlib').sha256(data).hexdigest()=='57dabd0b7e09faa663510cf4f30e55e606f4f6da2f537a0710faacc241f3d54d' else ();self.fit_skipped=0;self.misses=collections.Counter();self.layout_applied=0
        # Match the fully inspected common-event resource, not executable hashes
        # shared by different games. Reopen carries this validated contract.
        self.scene_profile=(__import__('hashlib').sha256(data).hexdigest()=='99060048cb2f724fb708e88aa4b0bbb3440176c9352d87fe2e19f65cb602b8ec') if scene_profile is None else scene_profile
        self.slots.scene_profile=self.scene_profile
        self.display_call_profile=(hashlib.sha256(data).hexdigest() in DISPLAY_CALL_CORES) if display_call_profile is None else display_call_profile
        self.slots.display_call_profile=self.display_call_profile
        resource_hash=hashlib.sha256(data).hexdigest()
        self.indirect_display_profile=indirect_display_profile or ('mixed-v35' if resource_hash==MIXED_CORE else 'my-v210' if resource_hash==MY_DISPLAY_CORE else 'cos-en' if resource_hash in DISPLAY_CALL_CORES else None)
        self.slots.indirect_display_profile=self.indirect_display_profile
        # Reopen inherits the proven profile, but only a matching schema enables it.
        if isinstance(project,bytes) and hashlib.sha256(project).hexdigest()==MY_DB_PROOF[1] and (resource_hash==MY_DB_PROOF[0] or indirect_display_profile=='my-v210-db'):
            self.indirect_display_profile='my-v210-db'
        self.slots.my_db_profile=self.indirect_display_profile=='my-v210-db'
        self.npc_script_profile=(isinstance(project,bytes) and
            (hashlib.sha256(data).hexdigest(),hashlib.sha256(project).hexdigest())==NPC_SCRIPT_PROOFS) if npc_script_profile is None else npc_script_profile
        self.slots.npc_script_profile=self.npc_script_profile

        common=data[:6]==b'\0W\0\0OL'
        db=common and data[7:10]==b'FM\0'
        if db:
            require(project is not None,'DB_VERSION')
            self.codec,fmt,self.prefix,self.compressed,self.body=database_payload(data,strict=self.export_schema_bound)
            self.counts=database(self.body,project,self.codec,fmt,self.slots)
        else:
            self.counts=(common_events if common else map_events)(data,self.slots)
            self.codec='utf-8' if data[6 if common else 16]==85 else 'cp932'
            n=(11 if data[10] in (147,204) else 0) if common else (25 if data[24] in (103,105) else 0)
            self.prefix=data[:n];self.compressed=bool(n)
            self.body=unpack(data[n+8:],int.from_bytes(data[n:n+4],'little')) if n else data
        if self.center_choices:require(len(self.slots.layout)==1,'LAYOUT_CONTRATO')
        self.dialogue_geometry=dialogue_geometry(self.slots)
        self.picture_capacity=picture_capacity(self.slots)
        self.picture_rows=collections.defaultdict(int)
        for a,_,role,src in self.slots:
            group=self.slots.picture_geometry.get(a)
            if role=='picture' and group in self.picture_capacity and not ESCAPE.search(src) and 1<=len(src.splitlines())<=4:
                self.picture_rows[group]=max(self.picture_rows[group],len(src.splitlines()))
        chosen={a for a,_,_,_ in self.slots}
        tracked=self.slots.field_inventory
        self.field_inventory=collections.Counter(parsed_string_fields=self.slots.field_count,
            verified_fields=0,unclassified_probable=0,unclassified_other=0,
            unclassified_empty=0,unclassified_decode_error=0,unclassified_untracked=self.slots.field_count-len(tracked))
        for offset,kind in tracked.items():
            self.field_inventory['verified_fields' if offset in chosen else 'verified_internal_fields' if kind=='internal' else 'unclassified_'+kind]+=1
        self.inventory_limited=self.slots.inventory_limited
        self.bare_e_fields=sum(any(m.group()==r'\E' and m.end()<len(v) and v[m.end()].isalpha() for m in ESCAPE.finditer(v)) for _,_,_,v in self.slots)
        tracked.clear()
        self.audit=collections.Counter(':'.join(map(str,k)) for a,k in self.slots.audit_fields.items() if a not in chosen)
        self.metadata_fields=dict(self.slots.metadata_fields)
        self.map_registry_ids=frozenset(self.slots.map_registry_ids);self.map_registry_counts=dict(self.slots.map_registry_counts)
        self.references=collections.Counter();self.reference_routes=collections.Counter()
        for _,_,role,value in self.slots:
            if role in ('dialogue','choice','picture'):
                for control in ESCAPE.findall(value):
                    m=re.match(r'\\(udb|cdb|sdb|cself|self|s)\[',control)
                    if m:
                        self.references[m[1]]+=1
                        if m[1] in ('udb','cdb','sdb'):
                            # Only fixed table/field IDs. Never guess at dynamic
                            # selectors or interpret contents of the referenced cell.
                            literal=re.fullmatch(r'\\(?:udb|cdb|sdb)\[([0-9]{1,5}):[0-9]{1,8}:([0-9]{1,5})\]',control)
                            key=f"{m[1]}:{literal[1]}:{literal[2]}" if literal else f"{m[1]}:dynamic"
                            if key in self.reference_routes or len(self.reference_routes)<512:self.reference_routes[key]+=1
                            else:self.reference_routes['other_routes_capped']+=1
    def reopen(self,data):return Resource(data,self.project,self.ascii_compat,self.character_message,self.center_choices,self.variable_dialogue,self.scene_profile,self.display_call_profile,self.npc_script_profile,self.indirect_display_profile)
    def normalized_body(self):
        if not self.slots.layout:return self.body
        body=bytearray(self.body)
        for start,value in self.slots.layout.items():body[start:start+len(value)]=value
        return bytes(body)
    def same_structure(self,other):
        if self.prefix!=other.prefix or self.counts!=other.counts or len(self.slots)!=len(other.slots):return False
        a=b=0;left=self.normalized_body();right=other.normalized_body()
        if len(self.slots.layout)!=len(other.slots.layout):return False
        for (p,q,role,original),(i,j,kind,current) in zip(self.slots,other.slots):
            if left[a:p]!=right[b:i] or role!=kind:return False
            if (p in self.slots.npc_scripts)!=(i in other.slots.npc_scripts):return False
            typed=p in self.slots.typed_npc_scripts
            if typed!=(i in other.slots.typed_npc_scripts):return False
            if p in self.slots.npc_scripts and npc_script_shape(original,typed)!=npc_script_shape(current,typed):return False
            a,b=q,j
        return left[a:]==right[b:]
    def structural_digest(self):
        # All non-display bytes and slot role/order, independent of old MT.
        h=hashlib.sha256(self.prefix);pos=0
        for a,b,role,_ in self.slots:
            block=self.body[pos:a];h.update(struct.pack('<I',len(block)));h.update(block)
            h.update(role.encode('ascii')+b'\0');pos=b
            if a in self.slots.npc_scripts:h.update(repr(npc_script_shape(_,a in self.slots.typed_npc_scripts)).encode('utf8'))
        h.update(self.body[pos:]);return h.hexdigest()
    def build(self,lookup):
        chunks=[];pos=0;changes=[];choices=0;self.probe_pairs=[];self.applied_offsets=set();self.fit_skipped=0;self.misses.clear();self.wrapped=0;self.fit_alternatives=0;self.picture_fit_recovered=0;self.encoding_normalized=0;self.status_rows_applied=0;self.status_rows_pending=0
        self.npc_script_pages_applied=0;self.npc_script_pages_pending=0
        body=self.normalized_body();self.layout_applied=sum(self.body[p:p+len(v)]!=v for p,v in self.slots.layout.items())
        # Resolve each display-variable domain atomically. Comparisons and
        # assignments reuse the same exact translation; no collision, no
        # missing value, no changed escape, no modified numeric operands.
        group_values={};self.menu_groups_applied=0;self.menu_groups_pending=0
        if self.slots.menu_groups:
            by_offset={a:v for a,_,_,v in self.slots}
            for gid,members in self.slots.menu_groups.items():
                values={by_offset[a] for a in members};mapped={};valid=True
                limit=max(16,max(map(width,values)))
                for src in values:
                    dst=lookup('choice',src)
                    if not dst or dst==src:valid=False;break
                    try:dst,_=display_encoding(dst,self.codec,self.ascii_compat)
                    except UnicodeError:valid=False;break
                    if (not visible_payload(dst) or ESCAPE.findall(src)!=ESCAPE.findall(dst) or width(dst)>limit
                        or any(unicodedata.category(c)=='Cc' for c in ESCAPE.sub('',dst)) or len(dst.encode(self.codec))>4095):
                        valid=False;break
                    mapped[src]=dst
                if valid and len(set(mapped.values()))==len(values):
                    group_values.update({a:mapped[by_offset[a]] for a in members});self.menu_groups_applied+=1
                else:self.menu_groups_pending+=1
        for start,end,role,src in self.slots:
            npc_done=0
            if src.strip() in LANGUAGE_IDS:continue
            if start in self.slots.menu_members:
                dst=group_values.get(start)
                if not dst:self.misses['variable_choice_pending']+=1;continue

            elif start in self.slots.npc_scripts:
                # Per-page translation, with the interpreter's control lines
                # never entering the model or the generic whole-field reflow.
                fn=getattr(lookup,'npc_page',lambda page:lookup('dialogue',page))
                dst,done,waiting,normal=npc_script_value(src,fn,self.codec,self.ascii_compat,start in self.slots.typed_npc_scripts)
                npc_done=done;self.npc_script_pages_pending+=done+waiting;self.encoding_normalized+=normal
            elif role=='hud':
                terms={'Condition:':'Estado:','Affection:':'Afecto:','Interest:':'Interés:'}
                dst=''.join(part if i%2 else re.sub(r'Condition:|Affection:|Interest:',lambda m:terms[m[0]],part) for i,part in enumerate(re.split('('+ESCAPE.pattern+')',src)))
            elif role=='picture' and (status:=drawn_label_rows(src)):
                # These rows are separate UI labels, not a dialogue. Apply
                # independently validated labels rather than discard the
                # entire dashboard if one unrelated row does not fit.
                result=[];limit=self.slots.limits.get(start,width(src))
                for prefix,label,suffix,ending in status:
                    if not label:
                        result.append(prefix+suffix+ending);continue
                    translated=lookup('choice',label)
                    if translated and translated!=label:
                        try:translated,_=display_encoding(translated,self.codec,self.ascii_compat)
                        except UnicodeError:translated=label
                    if translated and translated!=label and width(prefix+translated+suffix)>limit:
                        fit=getattr(lookup,'fit_alternative',None)
                        if fit:
                            translated=fit('choice',label,translated,max(1,limit-width(prefix+suffix)),self.ascii_compat or self.codec=='cp932') or label
                    if not translated or not re.fullmatch(r'[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ .-]{0,60}',translated) or width(prefix+translated+suffix)>limit:translated=label
                    if translated!=label:self.status_rows_applied+=1
                    else:self.status_rows_pending+=1
                    result.append(prefix+translated+suffix+ending)
                dst=''.join(result)
            elif start in self.slots.preserve_breaks:
                # Choice list is split by the game's interpreter; never join
                # physical lines or change their count/order.
                dst=getattr(lookup,'with_breaks',lookup)(role,src)
                if re.findall(r'\r\n|\r|\n',src)!=re.findall(r'\r\n|\r|\n',dst or ''):
                    self.misses['choice_layout']+=1;continue
            else:dst=lookup(translation_role(role,src),src)
            if not dst or src==dst:
                if ESCAPE.sub('',src).strip():self.misses[role]+=1
                continue
            if start not in self.slots.npc_scripts:
                try:dst,normal=display_encoding(dst,self.codec,self.ascii_compat)
                except UnicodeEncodeError:self.misses['encoding']+=1;continue
                self.encoding_normalized+=normal
            if ESCAPE.findall(src)!=ESCAPE.findall(dst):self.misses['control']+=1;continue
            if visible_payload(src) and not visible_payload(dst):
                self.misses['invisible_result']+=1;continue
            if any(unicodedata.category(c)=='Cc' and c not in '\n\r\t' for c in ESCAPE.sub('',dst)):
                self.misses['invalid_display_control']+=1;continue
            geometry=self.dialogue_geometry.get(self.slots.native_dialogue.get(start)) if start in self.slots.native_dialogue else None
            if geometry and not ESCAPE.search(src):
                # Preserve originally wider/taller layouts; apply only to
                # translated text, never to untouched source or other fields.
                columns=max(geometry[0],width(src));rows=max(geometry[1],len(src.splitlines()))
                if width(dst)>columns or len(dst.splitlines())>rows:
                    adjusted=wrap_dialogue(src,dst,columns,rows)
                    if adjusted is None:self.misses['dialogue_fit']+=1;self.fit_skipped+=1;continue
                    if adjusted!=dst:self.wrapped+=1;dst=adjusted
            limit=self.slots.limits.get(start)
            # Expand only to a width proven by another message using the
            # exact same draw command and event; no changes to coordinates.
            if role=='picture' and limit is not None and not ESCAPE.search(src) and (width(src)>=28 or len(src.splitlines())>1):
                group=self.slots.picture_geometry.get(start)
                observed=self.picture_capacity.get(group,0)
                if limit<width(dst)<=observed and len(dst.splitlines())<=len(src.splitlines()):
                    self.picture_fit_recovered+=1;limit=observed
                elif observed and translation_role(role,src)=='dialogue' and self.picture_rows.get(group,0)>1 and not ESCAPE.search(dst):
                    cols=max(width(src),observed);rows=max(len(src.splitlines()),self.picture_rows[group])
                    if width(dst)>cols or len(dst.splitlines())>rows:
                        adjusted=wrap_dialogue(src,dst,cols,rows)
                        if adjusted is not None and adjusted!=dst:
                            dst=adjusted;limit=cols;self.wrapped+=1;self.picture_fit_recovered+=1
            if limit is not None and width(dst)>limit:
                short={'save':'Gdar.','load':'Carg.','item':'Obj.','equip':'Eq.','system':'Sist.','continue':'Seguir','new game':'Nuevo','game end':'Salir','change settings':'Ajustes','title screen':'Título','confirm':'OK','delete':'Borrar','keyboard input':'Teclado','back':'Atrás','option':'Opc.','options':'Opc.','next':'Sig.','escape success chance':'Prob. de huida','use the arrow keys to navigate':'Flechas para navegar','press the cancel key to close':'Cancelar para cerrar'}
                key=ESCAPE.sub('',src).strip().casefold();fit=short.get(key)
                if fit:
                    # Only simple single token label with optional outer presentation codes.
                    visible=ESCAPE.sub('',src)
                    if visible in src and src.count(visible)==1:
                        dst=src.replace(visible,fit,1)
                        if self.ascii_compat or self.codec=='cp932':dst=compatible(dst)
                if width(dst)>limit:
                    alternative=getattr(lookup,'fit_alternative',None)
                    if alternative:
                        fitted=alternative(translation_role(role,src),src,dst,limit,self.ascii_compat or self.codec=='cp932')
                        if fitted:dst=fitted;self.fit_alternatives+=1
                if width(dst)>limit or ESCAPE.findall(src)!=ESCAPE.findall(dst):
                    self.fit_skipped+=1;self.misses['fit']+=1;continue
            try:raw=dst.encode(self.codec)
            except UnicodeEncodeError:self.misses['encoding']+=1;continue
            if not raw or b'\0' in raw or len(raw)>4095 or raw==self.body[start+4:end-1]:continue
            if raw.decode(self.codec).encode(self.codec)!=raw:continue
            self.npc_script_pages_applied+=npc_done;self.npc_script_pages_pending-=npc_done
            changes.append((start,end,role,raw.decode(self.codec)))
            chunks.extend((body[pos:start],struct.pack('<I',len(raw)+1),raw,b'\0'))
            pos=end;choices+=int(role=='choice')
        if not changes and not self.layout_applied:return self.source,0,0
        chunks.append(body[pos:]);payload=b''.join(chunks)
        if self.compressed:
            from lz4.block import compress
            block=compress(payload,store_size=False)
            out=self.prefix+struct.pack('<II',len(payload),len(block))+block
        else:out=self.prefix+payload
        verified=self.reopen(out)
        require(self.same_structure(verified) and verified.normalized_body()==verified.body,'RELECTURA')
        changed={p:v for p,e,k,v in changes}
        preferred=[];other=[]
        for (p,q,role,source),(_,_,_,value) in zip(self.slots,verified.slots):
            require(value==changed.get(p,source),'LITERAL')
            # These are actual complete field values after encoding and
            # geometry, not the bank's fragments or proposed alternatives.
            if p in changed and ((role in ('dialogue','picture') and 18<=len(source)<=240 and 18<=len(value)<=240) or (self.codec=='cp932' and role in ('choice','picture','hud') and 6<=len(source)<=32 and 6<=len(value)<=48 and not ESCAPE.search(source+value) and re.fullmatch(r'[A-Za-zÀ-ÿぁ-ヿ一-鿿][A-Za-zÀ-ÿぁ-ヿ一-鿿 ]+',source) and re.fullmatch(r'[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ ]+',value))):
                group=preferred if p in self.slots.priority else other
                if len(group)<64:group.append((source,value))
        self.probe_pairs=list(dict.fromkeys(preferred+other))[:64]
        self.applied_offsets=set(changed)
        return out,len(changes),choices


OPENING_E_STRUCTURES={'71ab70747311e0296f8f80c9e8b97c79448e129800806c1dec15b927fe86d1b2'}

# Private inspection proved these resource identities and opening event ranges.
# Only hashes/indices are stored here, not the text or assets of any game.
OPENING_COMMON_RANGES={
    DISPLAY_CALL_LOCALE_CORES['R18_BasicData_EN']:{985:37},
    DISPLAY_CALL_LOCALE_CORES['BasicData_EN']:{985:37},
    'e2e3555287bfe9f27eda39997e9f2bd577df5eea132d159febfd080387b23c30':{101:48,198:37},
    '924f2ea8be7faafe5b096e68d6cbc2e6a0ae977ae54d74b0548d817bae3bd173':{267:2,431:24,464:8},
}
OPENING_MAP_RANGES={
    '0e12b3d4bf65ab911df7bc47e4096644d3035bc27100daa9e844bcf90de944de':(0,81),
    'ed36afca7093fcb15c10e12f6a4f1771b547fa12118be00a82aeca074e4cec6e':(0,61),
    '955333008169d3ba25d454440ce1301455a94955f192aa36fde550b0878e781b':(219,239),
}
MY_OPENING_MAPS=frozenset((
    '03b19440068eef2289011c900acc9452840cbe697d8c60d491ef19aa9a111051',
    'ba365813fe9cc7a122061295c45c91b0893bcd7a9c46fe64e709e1d2d8b38ce5',
    'c8b74c79486bd657054ea99944b8b98256e1141825a232760433bc56a33f3681',
    '51ed04e756c6166f63700fb58fba9d6371b26f113375f47b524097fdbe3fd9ec',
))
MY_NEXT_OPENING_MAP='87a58a8e65e3017fc5305d753c0529c2188d6f0dcbb25d907cf5d7cdbbe4f32a'
def opening_priority(docs):
    """Prioritize direct startup maps and only their explicit common-event calls."""
    title=re.compile(r'(?i)(?:title(?:map)?|start(?:map)?|opening|prologue|intro|op)(?:[_ -]?\d+)?')
    calls=set();all_map_calls=set();marked=0;commons=[]
    for path,doc in docs.items():
        if not isinstance(doc,Resource):continue
        if path.suffix.lower()=='.mps':all_map_calls.update(doc.slots.calls.get(-1,()))
        if path.name.casefold()=='commonevent.dat':
            commons.append(doc)
            limits=OPENING_COMMON_RANGES.get(hashlib.sha256(doc.source).hexdigest(),{})
            if doc.indirect_display_profile=='my-v210':limits={211:100,238:64,558:80,606:80,1267:100,1270:48,1271:48}
            seen=collections.Counter()
            for p,_,role,_ in doc.slots:
                event=doc.slots.events.get(p)
                if role in ('dialogue','choice','picture') and seen[event]<limits.get(event,0):
                    doc.slots.priority.add(p);seen[event]+=1
            if seen:doc.opening_rank=0;marked+=1
            continue
        # Some shipped maps have numerical or localized filenames. Only the
        # inspected exact resource may activate a known opening range.
        span=OPENING_MAP_RANGES.get(hashlib.sha256(doc.source).hexdigest()) if path.suffix.lower()=='.mps' else None
        if doc.indirect_display_profile=='my-v210' and path.suffix.lower()=='.mps' and hashlib.sha256(doc.source).hexdigest() in MY_OPENING_MAPS:
            span=(0,len(doc.slots))
        if doc.indirect_display_profile=='my-v210' and path.suffix.lower()=='.mps' and hashlib.sha256(doc.source).hexdigest()==MY_NEXT_OPENING_MAP:
            selected=[a for a,_,role,_ in doc.slots if role in ('dialogue','choice','picture') and doc.slots.slot_pages.get(a) in ((2,0),(4,0))]
            doc.slots.priority.update(selected);doc.opening_rank=0;marked+=int(bool(selected))
        if doc.indirect_display_profile=='my-v210-db' and doc.slots.priority:
            doc.opening_rank=0;marked+=1
        if span:
            selected=[p for p,_,role,_ in doc.slots[span[0]:span[1]] if role in ('dialogue','choice','picture')]
            if selected:doc.slots.priority.update(selected);doc.opening_rank=0;marked+=1
        if path.suffix.lower()=='.mps' and title.fullmatch(path.stem):
            doc.opening_rank=0
            selected=[p for p,e,role,t in doc.slots if role in ('dialogue','choice','picture')][:128]
            doc.slots.priority.update(selected);marked+=int(bool(selected))
            calls.update(doc.slots.calls.get(-1,set()))
    for common in commons if calls else ():
        # Bounded direct call graph. No inference of branches or variables.
        direct=set(calls);first=set(direct)
        for event in sorted(first)[:32]:direct.update(common.slots.calls.get(event,set()))
        candidates=[(p,common.slots.events.get(p)) for p,e,role,t in common.slots if role=='dialogue' and common.slots.events.get(p) in direct]
        counts=collections.Counter()
        for p,event in candidates:
            if len(common.slots.priority)>=1200:break
            if counts[event]<96:common.slots.priority.add(p);counts[event]+=1
        if counts:common.opening_rank=0;marked+=1
    if not marked and not any(getattr(d.slots,'priority',()) or getattr(d,'opening_priority',()) for d in docs.values()):
        # Some title screens have no literal dialog. Sample the first pages of
        # short map scripts, rather than letting a huge common-event DB starve
        # these first scenes. No assumption that these maps are really loaded first.
        maps=sorted(((p,d) for p,d in docs.items() if isinstance(d,Resource) and p.suffix.lower()=='.mps' and d.slots),key=lambda x:(len(x[1].slots),x[0].name))
        for path,doc in maps[:8]:
            selected=[p for p,e,role,t in doc.slots if role in ('dialogue','choice')][:32]
            if selected:doc.slots.priority.update(selected);doc.opening_rank=0;marked+=1
    for common in commons:
        fingerprint=hashlib.sha256(common.source).hexdigest()
        if fingerprint not in DISPLAY_CALL_CORES:continue
        # Observed field in event 910, offset ordinal verified in each
        # locale. No story text or assets embedded. Nearby dialogue and
        # first pages of directly reachable NPC event groups get priority.
        point=782 if fingerprint==DISPLAY_CALL_LOCALE_CORES['R18_BasicData_EN'] else 593
        count=collections.Counter()
        common.slots.visible_miss_priority=set()
        for a,_,role,_ in common.slots:
            e=common.slots.events.get(a);count[e]+=1
            if role not in ('dialogue','choice','picture'):continue
            if e==910 and point-3<=count[e]<=point+3:
                common.slots.priority.add(a);common.slots.visible_miss_priority.add(a)
            elif e in all_map_calls and e is not None and 910<=e<985 and count[e]<=16:
                common.slots.priority.add(a)
    # An audited menu binding is high priority; the original assignments
    # and their comparisons are an atomic unit.
    for common in commons:
        if common.slots.menu_members:common.slots.priority.update(common.slots.menu_members)
    for path,doc in docs.items():
        if isinstance(doc,Resource) and path.suffix.lower()=='.mps' and doc.bare_e_fields and doc.structural_digest() in OPENING_E_STRUCTURES:
            selected=[p for p,_,role,_ in doc.slots if role in ('dialogue','choice')][:96]
            doc.slots.priority.update(selected);doc.opening_rank=0
            marked+=int(bool(selected))
    return marked

